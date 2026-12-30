"""Rain radar: sensors, map and settings."""

from __future__ import annotations

from datetime import timedelta
import io
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import numpy as np
from PIL import Image
import pytest
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.dmi_weather.const import CONF_DMI_URL, DOMAIN
from custom_components.dmi_weather.radar_image import SIZE, render_radar
from pydmi import DMIInvalidLocationError

from .conftest import make_radar_data
from .test_init import _setup

MAP = "image.dmi_roskilde_rain_radar"


async def _set_radar(hass: HomeAssistant, entry, on: bool, radius: int = 100) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_DMI_URL: "", "radar": on, "radar_radius": radius}
    )
    await hass.async_block_till_done()  # reload


async def test_sensors(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    await _setup(hass)
    expected = hass.states.get("sensor.dmi_roskilde_rain_expected_in")
    assert int(expected.state) == pytest.approx(22, abs=1)  # 30 min after an 8 min old scan
    assert expected.attributes["unit_of_measurement"] == "min"
    radar = mock_radar.get_radar.return_value
    assert expected.attributes["expected_at"] == radar.rain_expected_at.isoformat()
    assert expected.attributes["observed"] == radar.time.isoformat()

    nearest = hass.states.get("sensor.dmi_roskilde_nearest_rain")
    assert nearest.state == "30.0"
    assert nearest.attributes["bearing_deg"] == 271
    rate = hass.states.get("sensor.dmi_roskilde_rain_rate_radar")
    assert rate.state == "0.0"
    assert rate.attributes["unit_of_measurement"] == "mm/h"
    assert rate.attributes["attribution"].startswith("Data from DMI")
    assert hass.states.get("sensor.dmi_roskilde_rain_speed") is None  # disabled by default


async def test_no_rain_in_sight(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    mock_radar.get_radar.return_value = make_radar_data(
        nearest_rain_km=None, nearest_rain_bearing_deg=None, motion=None, rain_expected_at=None
    )
    await _setup(hass)
    assert hass.states.get("sensor.dmi_roskilde_rain_expected_in").state == "unknown"
    assert hass.states.get("sensor.dmi_roskilde_nearest_rain").state == "unknown"
    assert hass.states.get("sensor.dmi_roskilde_rain_rate_radar").state == "0.0"


async def test_old_images_are_not_shown_as_now(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    mock_radar.get_radar.return_value = make_radar_data(minutes_old=50)
    await _setup(hass)
    for entity in ("sensor.dmi_roskilde_rain_expected_in", MAP):
        assert hass.states.get(entity).state == "unavailable"


async def test_radar_failure_only_affects_radar(hass: HomeAssistant, mock_dmi) -> None:
    entry = await _setup(hass)  # radar client fails (autouse fixture)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("weather.dmi_roskilde").state == "cloudy"
    assert hass.states.get(MAP).state == "unavailable"


async def test_map_is_served_and_updated(
    hass: HomeAssistant, mock_dmi, mock_radar, hass_client: ClientSessionGenerator
) -> None:
    entry = await _setup(hass)
    client = await hass_client()
    first = hass.states.get(MAP).state
    with patch(
        "custom_components.dmi_weather.image.render_radar", side_effect=render_radar
    ) as render:
        for _ in range(2):
            response = await client.get(f"/api/image_proxy/{MAP}")
            assert response.status == 200
            assert response.content_type == "image/gif"
            assert (await response.read()).startswith(b"GIF89a")
        assert render.call_count == 1  # drawn once per set of radar images

        # Same images again: nothing to draw, and no new picture is announced.
        await entry.runtime_data.radar.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(MAP).state == first

        mock_radar.get_radar = AsyncMock(return_value=make_radar_data(minutes_old=7))
        await entry.runtime_data.radar.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(MAP).state != first
        await client.get(f"/api/image_proxy/{MAP}")
        assert render.call_count == 2


async def test_turn_off_and_change_radius(hass: HomeAssistant, mock_dmi, mock_radar) -> None:
    entry = await _setup(hass)
    registry = er.async_get(hass)
    unique = {("image", "radar_map"), ("sensor", "radar_rain_expected")}
    for platform, key in unique:
        assert registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")

    await _set_radar(hass, entry, on=True, radius=50)
    assert entry.options["radar_radius"] == 50
    assert hass.states.get(MAP).state != "unavailable"

    await _set_radar(hass, entry, on=False)
    assert entry.runtime_data.radar is None
    for platform, key in unique:
        assert not registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


async def test_outside_the_radars(hass: HomeAssistant, mock_dmi) -> None:
    with patch(
        "custom_components.dmi_weather.coordinator.DMIRadarAsync",
        side_effect=DMIInvalidLocationError("outside"),
    ):
        entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(MAP) is None
    assert hass.states.get("weather.dmi_roskilde").state == "cloudy"


@pytest.mark.parametrize("radius", [25, 100, 150])
def test_map_animation(radius: int) -> None:
    tz = dt_util.get_time_zone("Europe/Copenhagen")
    image = Image.open(io.BytesIO(render_radar(make_radar_data(), radius, tz)))
    assert image.size == (SIZE, SIZE)
    assert image.n_frames == 13  # last hour (7) + next hour (6)
    assert image.info["loop"] == 0


def test_map_shows_rain_reaching_the_location() -> None:
    radar = make_radar_data()
    image = Image.open(io.BytesIO(render_radar(radar, 100, dt_util.UTC)))

    def reddish(index: int, km_east: float) -> bool:
        image.seek(index)
        x = SIZE / 2 + km_east * SIZE / 200
        red, green, blue = np.asarray(image.convert("RGB"))[SIZE // 2 + 14, int(x)]
        return red > 180 and blue < 90 and green < 190

    # Rain covers 30-35 km west now, and moves 10 km per frame.
    assert reddish(6, -32) and not reddish(6, -12)
    assert reddish(8, -12) and not reddish(8, -32)


def test_map_without_motion_has_no_forecast() -> None:
    radar = make_radar_data(motion=None, rain_expected_at=None)
    image = Image.open(io.BytesIO(render_radar(radar, 100, dt_util.UTC)))
    assert image.n_frames == 7
    assert radar.frames[-1].time - radar.frames[0].time == timedelta(hours=1)
