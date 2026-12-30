"""The dashboard card: its files, the data it asks for, and the history setting."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from http import HTTPStatus
import io
from itertools import pairwise
from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from PIL import Image
import pytest
from pytest_homeassistant_custom_component.common import MockUser, async_fire_time_changed
from pytest_homeassistant_custom_component.typing import (
    ClientSessionGenerator,
    WebSocketGenerator,
)

from custom_components.dmi_weather.const import (
    CONF_DMI_URL,
    DOMAIN,
    RADAR_FILL_INTERVAL,
    RADAR_UPDATE_INTERVAL,
)
from pydmi import DMIConnectionError

from .conftest import make_radar_data
from .test_init import _setup

MAP = "image.dmi_roskilde_rain_radar"


async def _describe(client, entity_id: str = MAP) -> dict:
    await client.send_json_auto_id({"type": "dmi_weather/radar", "entity_id": entity_id})
    return await client.receive_json()


async def test_card_is_served_and_loaded(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    # The frontend itself isn't installed here; only its list of modules is needed.
    hass.config.components.add("frontend")
    modules = hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *_: None, [])
    assert await async_setup_component(hass, DOMAIN, {})
    (url,) = modules.urls
    assert url.startswith("/dmi_weather/frontend/dmi-radar-card.js?v=")
    client = await hass_client_no_auth()
    for path in (url, "/dmi_weather/frontend/radar_map.json"):
        response = await client.get(path)
        assert response.status == HTTPStatus.OK


async def test_works_without_frontend(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    await _setup(hass)
    assert hass.states.get(MAP) is not None


async def test_frames(  # noqa: PLR0917
    hass: HomeAssistant,
    mock_dmi,
    mock_radar,
    hass_ws_client: WebSocketGenerator,
    hass_client: ClientSessionGenerator,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    entry = await _setup(hass)
    radar = mock_radar.get_radar.return_value
    result = (await _describe(await hass_ws_client(hass)))["result"]
    frames = result["frames"]
    assert [f["step"] for f in frames] == [0] * 7 + [10, 20, 30, 40, 50, 60]
    assert all(b["time"] - a["time"] == 600 for a, b in pairwise(frames))
    assert frames[6]["time"] == int(radar.time.timestamp())
    assert result["radius_km"] == 100
    assert result["grid"]["size"] == 800
    assert result["grid"]["projdef"] == radar.grid.projdef

    client = await hass_client()

    async def picture(frame: dict) -> Image.Image:
        response = await client.get(frame["url"])
        assert response.status == HTTPStatus.OK
        assert "private" in response.headers["Cache-Control"]
        return Image.open(io.BytesIO(await response.read())).convert("RGBA")

    now, later = await picture(frames[6]), await picture(frames[9])
    assert now.size == (800, 800)
    assert now.getpixel((335, 400))[3] > 200  # rain
    assert now.getpixel((400, 400))[3] == 0  # dry: the map shows through
    assert 0 < now.getpixel((795, 400))[3] < 255  # outside the radars
    assert later.getpixel((395, 400))[3] > 200  # moved 60 pixels in 30 minutes

    stamp = frames[6]["time"]
    base = f"/api/dmi_weather/radar/{entry.entry_id}"
    for path, status in {
        f"{base}/{stamp}/15": HTTPStatus.NOT_FOUND,  # no such step
        f"{base}/{frames[5]['time']}/10": HTTPStatus.NOT_FOUND,  # forecast from an old image
        f"{base}/{stamp + 1}/0": HTTPStatus.NOT_FOUND,
        f"/api/dmi_weather/radar/other/{stamp}/0": HTTPStatus.NOT_FOUND,
        f"{base}/now/0": HTTPStatus.BAD_REQUEST,
        f"{base}/{'9' * 30}/0": HTTPStatus.NOT_FOUND,
    }.items():
        assert (await client.get(path)).status == status, path
    response = await (await hass_client_no_auth()).get(frames[6]["url"])
    assert response.status == HTTPStatus.UNAUTHORIZED


async def test_no_forecast_without_motion(
    hass: HomeAssistant, mock_dmi, mock_radar, hass_ws_client: WebSocketGenerator
) -> None:
    mock_radar.get_radar.return_value = make_radar_data(motion=None)
    await _setup(hass)
    result = (await _describe(await hass_ws_client(hass)))["result"]
    assert [f["step"] for f in result["frames"]] == [0] * 7


async def test_only_radar_images(
    hass: HomeAssistant,
    mock_dmi,
    mock_radar,
    hass_ws_client: WebSocketGenerator,
    hass_admin_user: MockUser,
) -> None:
    entry = await _setup(hass)
    client = await hass_ws_client(hass)
    for entity_id in ("weather.dmi_roskilde", "image.unknown"):
        assert (await _describe(client, entity_id))["error"]["code"] == "not_found"

    hass_admin_user.groups = []
    hass_admin_user.mock_policy({})
    assert (await _describe(client))["error"]["code"] == "unauthorized"
    hass_admin_user.mock_policy({"entities": True})
    assert (await _describe(client))["success"]

    await hass.config_entries.async_unload(entry.entry_id)
    assert (await _describe(client))["error"]["code"] == "not_found"


async def test_old_images_are_not_offered(
    hass: HomeAssistant, mock_dmi, mock_radar, hass_ws_client: WebSocketGenerator
) -> None:
    mock_radar.get_radar.return_value = make_radar_data(minutes_old=50)
    await _setup(hass)
    assert (await _describe(await hass_ws_client(hass)))["error"]["code"] == "not_found"


async def test_history_setting(hass: HomeAssistant, mock_dmi) -> None:
    with patch("custom_components.dmi_weather.coordinator.DMIRadarAsync") as cls:

        def client(*args, history: timedelta, **kwargs):
            return AsyncMock(history=history, get_radar=AsyncMock(return_value=make_radar_data()))

        cls.side_effect = client
        entry = await _setup(hass)
        assert cls.call_args.kwargs["history"] == timedelta(hours=2)
        # Less than the coordinator's interval, so that no update is skipped.
        kept = cls.call_args.kwargs["update_interval"]
        assert timedelta(minutes=4) < kept < RADAR_UPDATE_INTERVAL

        async def configure(**settings) -> None:
            flow = await hass.config_entries.options.async_init(entry.entry_id)
            await hass.config_entries.options.async_configure(
                flow["flow_id"], {CONF_DMI_URL: "", **settings}
            )
            await hass.async_block_till_done()

        await configure(radar_radius=50)
        assert cls.call_count == 1  # the images are kept
        await configure(radar_history=6)
        assert cls.call_count == 2
        assert cls.call_args.kwargs["history"] == timedelta(hours=6)
        assert entry.options["radar_history"] == 6


async def test_history_fills_quickly(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    """Older images come a few per update: ask again soon until there are no more."""
    everything = make_radar_data(frames=19)

    def images(count: int):
        return replace(everything, frames=everything.frames[-count:])

    get_radar = mock_radar.get_radar
    get_radar.return_value = images(2)
    entry = await _setup(hass)
    radar = entry.runtime_data.radar
    assert radar.update_interval == RADAR_FILL_INTERVAL
    for count in (8, 14, 19):
        get_radar.return_value = images(count)
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=17))
        await hass.async_block_till_done()
        assert len(radar.data.frames) == count
        get_radar.assert_awaited_with(force=True)
        assert radar.update_interval == RADAR_FILL_INTERVAL
    await radar.async_refresh()  # no more images
    assert radar.update_interval == RADAR_UPDATE_INTERVAL
    await radar.async_refresh()
    get_radar.assert_awaited_with(force=False)

    # No hurry when DMI has problems.
    get_radar.return_value, radar.update_interval = images(2), RADAR_FILL_INTERVAL
    get_radar.side_effect = DMIConnectionError("offline")
    await radar.async_refresh()
    assert radar.update_interval == RADAR_UPDATE_INTERVAL


@pytest.mark.parametrize("name", ["dmi-radar-card.js", "radar_map.json"])
def test_no_outside_services(name: str) -> None:
    text = (Path("custom_components/dmi_weather/frontend") / name).read_text()
    links = [part.split('"')[0] for part in text.split("https://")[1:]]
    assert links in ([], ["github.com/briis/ha-dmi-weather#radar-card"])
