"""The DMI Weather integration."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from pydmi import DMIInvalidLocationError

from .const import (
    CONF_DMI_URL,
    CONF_LIGHTNING,
    CONF_LIGHTNING_RADIUS,
    CONF_OBS_MAX_DISTANCE,
    CONF_OBSERVATIONS,
    CONF_RADAR,
    DEFAULT_LIGHTNING_RADIUS,
    DEFAULT_OBS_MAX_DISTANCE,
    DOMAIN,
    REFRESH_INTERVAL,
)
from .coordinator import (
    DMIConfigEntry,
    DMICoordinator,
    DMILightningCoordinator,
    DMIObservationCoordinator,
    DMIRadarCoordinator,
    forget_clients,
    get_clients,
)
from .dmi_link import suggest_dmi_url
from .radar_card import async_register_radar_card

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.IMAGE, Platform.SENSOR, Platform.WEATHER]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Make the radar card available on dashboards."""
    await async_register_radar_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DMIConfigEntry) -> bool:
    """Set up DMI Weather from a config entry."""
    coordinator = DMICoordinator(hass, entry)
    # "Visit" link: the user's own dmi.dk link, else the nearest place (file read -> executor).
    coordinator.dmi_url = entry.options.get(CONF_DMI_URL) or await hass.async_add_executor_job(
        suggest_dmi_url, entry.data[CONF_LATITUDE], entry.data[CONF_LONGITUDE]
    )
    await coordinator.async_config_entry_first_refresh()
    # Observations, lightning and radar are optional (options, default on). A failure
    # in one of them must not stop the forecast, so no first_refresh here.
    if entry.options.get(CONF_OBSERVATIONS, True):
        coordinator.observations = DMIObservationCoordinator(
            hass, entry, entry.options.get(CONF_OBS_MAX_DISTANCE, DEFAULT_OBS_MAX_DISTANCE)
        )
        await coordinator.observations.async_refresh()
    if entry.options.get(CONF_LIGHTNING, True):
        coordinator.lightning = DMILightningCoordinator(
            hass, entry, entry.options.get(CONF_LIGHTNING_RADIUS, DEFAULT_LIGHTNING_RADIUS)
        )
        await coordinator.lightning.async_refresh()
    if entry.options.get(CONF_RADAR, True):
        try:
            coordinator.radar = DMIRadarCoordinator(hass, entry)
        except DMIInvalidLocationError as err:
            _LOGGER.info("No DMI radar for this location: %s", err)
        else:
            await coordinator.radar.async_refresh()
    # Sources turned off: drop their clients so turning them on again starts fresh.
    clients = get_clients(hass, entry)
    if coordinator.observations is None:
        clients.observations = None
    if coordinator.lightning is None:
        clients.lightning = None
    if coordinator.radar is None:
        clients.radar = None
    _remove_disabled_entities(hass, entry, coordinator)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def _refresh_entities(_now: datetime) -> None:
        """Re-render entities so interpolated "now" values move between API calls.

        Uses the forecast already in memory - this does not contact DMI.
        """
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_time_interval(hass, _refresh_entities, REFRESH_INTERVAL))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DMIConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: DMIConfigEntry) -> None:
    """Entry deleted: forget its clients (they are kept across reloads otherwise)."""
    forget_clients(hass, entry)


def _remove_disabled_entities(
    hass: HomeAssistant, entry: DMIConfigEntry, coordinator: DMICoordinator
) -> None:
    """Remove entities of data sources that are turned off (or do not cover the location)."""
    remove_prefixes: list[str] = []
    if coordinator.observations is None or coordinator.observations.no_stations:
        remove_prefixes.append(f"{entry.entry_id}_observed_")
    if coordinator.lightning is None:
        # Only the strike sensors - not the forecast's "lightning_probability".
        remove_prefixes.append(f"{entry.entry_id}_lightning_strike")
    if coordinator.radar is None:
        remove_prefixes.append(f"{entry.entry_id}_radar_")
    if not remove_prefixes:
        return
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.startswith(tuple(remove_prefixes)):
            registry.async_remove(entity.entity_id)
