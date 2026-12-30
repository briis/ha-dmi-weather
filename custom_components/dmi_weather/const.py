"""Constants for the DMI Weather integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "dmi_weather"

DEFAULT_NAME: Final = "DMI"

# Option: link to the location on dmi.dk ("Visit" button). Empty = nearest place.
CONF_DMI_URL: Final = "dmi_url"

# Optional data sources (options). Both on by default; existing entries without
# the option behave as "on".
CONF_FORECAST: Final = "forecast"  # default on; off = only the other sources
CONF_OBSERVATIONS: Final = "observations"
# Farthest station whose measurements the weather entity may use (km). Beyond it
# the weather entity uses the forecast; the "observed" sensors are unaffected.
# 0 = weather entity never uses observations. Default = pydmi's own limit, so
# existing entries keep their behaviour.
CONF_OBS_MAX_DISTANCE: Final = "observations_max_distance"
DEFAULT_OBS_MAX_DISTANCE: Final = 50
CONF_LIGHTNING: Final = "lightning"
CONF_LIGHTNING_RADIUS: Final = "lightning_radius"
DEFAULT_LIGHTNING_RADIUS: Final = 50

CONF_RADAR: Final = "radar"
# How far from the location the radar map reaches (km). Does not affect the sensors.
CONF_RADAR_RADIUS: Final = "radar_radius"
DEFAULT_RADAR_RADIUS: Final = 100
# How far back the radar map goes (hours).
CONF_RADAR_HISTORY: Final = "radar_history"
DEFAULT_RADAR_HISTORY: Final = 2

# A new radar image comes every 10 minutes; polling every 5 gets it soon after.
RADAR_UPDATE_INTERVAL: Final = timedelta(minutes=5)
# While older radar images are being fetched, a few per update.
RADAR_FILL_INTERVAL: Final = timedelta(seconds=15)
# Rain moves: older radar images than this say nothing about now.
RADAR_MAX_AGE: Final = timedelta(minutes=45)

# Lightning: poll interval, and what counts as "thunder here" for the condition.
LIGHTNING_UPDATE_INTERVAL: Final = timedelta(minutes=5)
LIGHTNING_NEARBY_KM: Final = 20.0
LIGHTNING_RECENT: Final = timedelta(minutes=15)

# HARMONIE runs every 3 hours. Polling every 30 minutes picks up a new run
# within half an hour and keeps the load on DMI's free API negligible.
UPDATE_INTERVAL: Final = timedelta(minutes=30)
# Home Assistant may update up to a second early. The clients keep their data for this
# much less than the interval, or such an update would get the old data once more.
UPDATE_MARGIN: Final = timedelta(seconds=30)

# If a forecast update fails, keep showing the last good forecast for up to this
# long, and retry this often until an update succeeds.
FORECAST_MAX_STALE: Final = timedelta(hours=6)
FORECAST_RETRY_INTERVAL: Final = timedelta(minutes=2)

# Stations report every 10 minutes.
OBS_UPDATE_INTERVAL: Final = timedelta(minutes=10)

# While the chance of precipitation is missing (DMI busy), poll this often.
# pydmi then retries only the ensemble request; the forecast stays cached.
PROBABILITY_RETRY_INTERVAL: Final = timedelta(minutes=5)

# How often entities re-render the current conditions, which pydmi interpolates
# between hourly steps. Local only - no API calls.
REFRESH_INTERVAL: Final = timedelta(minutes=5)

MANUFACTURER: Final = "DMI (Danmarks Meteorologiske Institut)"
MODEL: Final = "HARMONIE DINI forecast"
