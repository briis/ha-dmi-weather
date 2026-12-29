"""Rain radar map for DMI Weather."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from pydmi import ATTRIBUTION

from .const import CONF_RADAR_RADIUS, DEFAULT_RADAR_RADIUS
from .coordinator import DMIConfigEntry, DMICoordinator, DMIRadarCoordinator
from .entity import dmi_device_info
from .radar_image import render_radar


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DMIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the radar map."""
    if entry.runtime_data.radar is not None:
        async_add_entities([DMIRadarImage(hass, entry.runtime_data)])


class DMIRadarImage(CoordinatorEntity[DMIRadarCoordinator], ImageEntity):
    """Animated radar map: the last hour, and the next hour if the motion is known."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "radar_map"
    _attr_content_type = "image/gif"

    def __init__(self, hass: HomeAssistant, forecast: DMICoordinator) -> None:
        assert forecast.radar is not None
        super().__init__(forecast.radar)
        ImageEntity.__init__(self, hass)
        entry = forecast.config_entry
        self._attr_unique_id = f"{entry.entry_id}_radar_map"
        self._attr_device_info = dmi_device_info(forecast)
        self._radius_km = entry.options.get(CONF_RADAR_RADIUS, DEFAULT_RADAR_RADIUS)
        self._shown: tuple[datetime, ...] = ()  # times of the frames in the image
        self._image: bytes | None = None
        self._note_new_frames()

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.current is not None

    def _note_new_frames(self) -> None:
        """Announce a new image when frames were added; it is drawn when asked for."""
        if (radar := self.coordinator.current) is None:
            return
        times = tuple(frame.time for frame in radar.frames)
        if times != self._shown:
            self._shown = times
            self._image = None
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._note_new_frames()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        if self._image is None and (radar := self.coordinator.current) is not None:
            shown = self._shown
            image = await self.hass.async_add_executor_job(
                render_radar, radar, self._radius_km, dt_util.get_default_time_zone()
            )
            if shown != self._shown:  # new frames came meanwhile
                return image
            self._image = image
        return self._image
