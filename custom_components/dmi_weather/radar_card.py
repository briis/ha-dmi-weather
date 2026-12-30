"""Serves the dashboard card for the rain radar, and the radar images it shows."""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import KEY_HASS, HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
import voluptuous as vol

from pydmi import ATTRIBUTION
from pydmi.radar import Radar

from .const import CONF_RADAR_RADIUS, DEFAULT_RADAR_RADIUS, DOMAIN
from .coordinator import DMIConfigEntry
from .radar_image import frame_png

STATIC_URL = f"/{DOMAIN}/frontend"
FRAME_URL = "/api/dmi_weather/radar/{entry_id}/{stamp}/{step}"
FORECAST_STEPS = (10, 20, 30, 40, 50, 60)


async def async_register_radar_card(hass: HomeAssistant) -> None:
    """Serve the card and load it on all dashboards; no resource to add by hand."""
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
    )
    hass.http.register_view(RadarFrameView())
    websocket_api.async_register_command(hass, ws_radar)
    if "frontend" in hass.config.components:
        # The version makes browsers fetch the card again after an update.
        add_extra_js_url(hass, f"{STATIC_URL}/dmi-radar-card.js?v={integration.version}")


def _loaded_entry(hass: HomeAssistant, entry_id: str | None) -> DMIConfigEntry | None:
    entry = hass.config_entries.async_get_entry(entry_id) if entry_id else None
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry


def _current(entry: DMIConfigEntry | None) -> Radar | None:
    radar = entry.runtime_data.radar if entry else None
    return radar.current if radar is not None and radar.last_update_success else None


@websocket_api.websocket_command(
    {vol.Required("type"): "dmi_weather/radar", vol.Required("entity_id"): str}
)
@callback
def ws_radar(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Describe the frames behind a radar image entity."""
    entity_id = msg["entity_id"]
    if not connection.user.permissions.check_entity(entity_id, "read"):
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Unauthorized")
        return
    registered = er.async_get(hass).async_get(entity_id)
    if registered is None or registered.platform != DOMAIN or registered.domain != "image":
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Not a DMI radar image")
        return
    entry = _loaded_entry(hass, registered.config_entry_id)
    if entry is None or (radar := _current(entry)) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No current radar images")
        return

    def frame(time: datetime, step: int) -> dict[str, Any]:
        stamp = int(time.timestamp())
        return {
            "time": stamp + step * 60,
            "step": step,
            "url": FRAME_URL.format(entry_id=entry.entry_id, stamp=stamp, step=step),
        }

    grid = radar.grid
    connection.send_result(
        msg["id"],
        {
            "latitude": radar.latitude,
            "longitude": radar.longitude,
            "radius_km": entry.options.get(CONF_RADAR_RADIUS, DEFAULT_RADAR_RADIUS),
            "grid": {
                "projdef": grid.projdef,
                "x0": grid.x0,
                "y0": grid.y0,
                "pixel_m": grid.pixel_m,
                "size": grid.shape[0],
            },
            "frames": [frame(f.time, 0) for f in radar.frames]
            + [frame(radar.time, step) for step in FORECAST_STEPS if radar.motion],
            "attribution": ATTRIBUTION,
        },
    )


class RadarFrameView(HomeAssistantView):
    """One radar image as PNG. Needs a signed-in user, like the image entity."""

    url = FRAME_URL
    name = "api:dmi_weather:radar"

    async def get(self, request: web.Request, entry_id: str, stamp: str, step: str) -> web.Response:
        hass = request.app[KEY_HASS]
        radar = _current(_loaded_entry(hass, entry_id))
        try:
            time, minutes = int(stamp), int(step)
        except ValueError:
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        frames = {int(f.time.timestamp()): f for f in radar.frames} if radar else {}
        frame = frames.get(time)
        if frame is None or (
            minutes and (minutes not in FORECAST_STEPS or frame is not radar.frames[-1])
        ):
            return web.Response(status=HTTPStatus.NOT_FOUND)

        def draw() -> bytes | None:
            if not minutes:
                return frame_png(frame)
            moved = radar.forecast_frames((minutes,))
            return frame_png(moved[0]) if moved else None

        if (body := await hass.async_add_executor_job(draw)) is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(
            body=body,
            content_type="image/png",
            # A frame never changes, so each browser fetches it once.
            headers={"Cache-Control": "private, max-age=43200, immutable"},
        )
