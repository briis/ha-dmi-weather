# Changelog

All notable changes to this integration are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.5.0] - 2026-12-30

### Added
- **Rain radar** from DMI's radars, every 5 minutes, where they reach (Denmark and nearby). New image entity **Rain radar**: an animated map of the last hours, followed by the next hour extrapolated from how the rain moves. New sensors: **Rain expected in** (minutes until rain, up to 2 hours ahead; 0 = raining), **Rain rate (radar)**, **Nearest rain** (distance, with direction) and **Rain speed** (disabled by default).
- **Radar card** for dashboards: the same radar with play/pause, a timeline and zoom. It comes with the integration; add it with **Add card** and search for *DMI Radar*.
- **Settings**: turn the radar on or off, set how far the map reaches (25–150 km, default 100), and how many hours back it goes (1–6, default 2). Existing installations get the radar turned on.
- **Forecast and weather entity** can be turned off in the settings, for example to use only the rain radar next to another weather integration. The weather entity and the forecast sensors are then removed, and no forecast is requested. It stays on in existing installations.

### Changed
- Requires `pydmi-weather[radar]==0.7.0`, which also installs `pyfive` to read DMI's radar files.
- The README explains what happens when DMI answers "Server is busy" (HTTP 429).
- The Marketplace page leaves out the README's installation and development sections (Home Assistant 2026.12 and later).

### Fixed
- Adding a location failed with *Unexpected error from DMI* when DMI answered "Server is busy" (HTTP 429). The location is now added anyway, and Home Assistant keeps trying until DMI answers.
- Every second update could be skipped, because Home Assistant sometimes asks a moment before the data counts as old. Observations and lightning could then be twice as old as intended.

### Removed
- `info.md`: the Marketplace shows the README.

## [0.4.2] - 2026-11-17

### Added
- **Max station distance for the weather entity** (Settings, 0–50 km, default 50). The weather entity only uses a measurement if its station is within this distance; otherwise it uses the forecast for the location itself. 0 = forecast only. A station 15–20 km away can have quite different weather: on a clear night the airport cools down fast while it stays cloudy and several degrees warmer at home, and its cloud cover can turn the condition *sunny* under an overcast sky. The **Observed** sensors are not affected and still show the nearest station's values. Existing installations keep the current behaviour (50 km).

## [0.4.1] - 2026-11-09

### Fixed
- Changing a setting (e.g. the lightning radius) could make the whole integration unavailable for several minutes with timeout errors. Changing a setting reloads the integration, and every reload started from scratch: it requested the forecast, the ensemble, the station list, the stations and the lightning data from DMI in one burst. The DMI clients and their caches are now kept across reloads, so only what changed is requested.
- A failed forecast update no longer makes everything unavailable. The last good forecast (up to 6 hours old) is kept, and the forecast is retried every 2 minutes until it succeeds. A failure in observations or lightning only affects their own sensors.

## [0.4.0] - 2026-11-09

### Added
- **Lightning** near the location, from DMI's Lightning Data API, every 5 minutes. New sensors: **Lightning strikes last hour**, **Nearest lightning strike** (distance, with direction, time and current as attributes) and **Last lightning strike** (time), plus **Lightning strikes last 10 min** (disabled by default).
- A strike within 20 km in the last 15 minutes sets the weather condition to *lightning* / *lightning-rainy*.
- **Settings** (setup step 2 and **Configure**): turn observations and lightning on or off, and set the lightning radius (10–300 km, default 50). Turning a source off removes its sensors and stops its requests. Existing installations keep both on.

### Changed
- Requires `pydmi-weather==0.5.0`. The chance of precipitation request may now take up to 60 seconds, and a warning is only logged after 3 failed attempts in a row.
- Setup step 2 is now called **Settings** (was "Link to dmi.dk").

## [0.3.0] - 2026-11-09

### Added
- **Observed values** from DMI's weather stations, every 10 minutes. For each measurement, the nearest station (within 50 km) that measures it is used, for example Roskilde Lufthavn for temperature and wind, and Sjælsmark for solar radiation.
- The weather entity's **current conditions** now come from these measurements, with the forecast as a fallback for anything not measured. The condition is derived from what is measured right now (precipitation in the last 10 minutes, cloud cover, visibility, wind).
- New sensors: **Observed temperature, humidity, pressure, wind speed, wind gust, wind bearing, precipitation 10 min, precipitation 1 hour, cloud cover, solar radiation**, plus dew point, visibility and sunshine (disabled by default). Each shows the station, distance and time of the measurement as attributes.

### Changed
- Requires `pydmi-weather==0.4.0`.
- About 12 extra requests to DMI per hour (one per station every 10 minutes) plus the station list once a day.

## [0.2.2] - 2026-11-09

### Fixed
- The chance of precipitation could stay empty for up to 30 minutes after a restart, when DMI answered "Server is busy" (HTTP 429). It is now retried after 5 minutes, without fetching the forecast again (pydmi-weather 0.3.1).

### Changed
- Fewer requests to DMI: the ensemble forecast (chance of precipitation) is fetched at most once an hour and reused in between, with a 2-second pause after the forecast request. The setup no longer requests the ensemble.
- Requires `pydmi-weather==0.3.1`.

## [0.2.1] - 2026-11-09

### Added
- The device's **Visit** button now opens the location's page on dmi.dk (with DMI's longer forecast) instead of DMI's Open Data page. The nearest place is found automatically from a bundled list of places (GeoNames, CC BY 4.0). No requests are made for this. Existing installations get the link automatically.
- A new setup step and an options page (**Configure**) where the link can be changed to any address on dmi.dk.

## [0.2.0] - 2026-11-09

### Changed
- Requires `pydmi-weather==0.3.0`.

### Added
- **Chance of precipitation** (0–100 %, in steps of 10) in the hourly and daily forecasts, and as a new sensor for the current hour. It is the chance of at least 0.1 mm, calculated from DMI's ensemble forecast. The daily value is the highest hourly chance that day. This adds one request to DMI per update (every 30 minutes).
- README and info.md: section on the forecast length (about 2½ days, DMI's HARMONIE limit) and why dmi.dk's 7–10 day forecast is not available.

## [0.1.2] - 2026-11-09

### Fixed
- The current condition could say *Rainy* while the hourly forecast for the same hour showed *Cloudy*. The condition is now derived from the same rounded precipitation amount that is displayed (pydmi-weather 0.2.1).

### Changed
- An hour now needs at least 0.3 mm of precipitation to show as rain or snow (previously 0.1 mm). Hours with only a trace now show a cloud, matching dmi.dk.
- Requires `pydmi-weather==0.2.1`.
- The Marketplace now shows a short project description (`info.md`) instead of the full README.

### Added
- `info.md` and this changelog.

## [0.1.1] - 2026-11-09

### Added
- Current conditions are interpolated between the two hourly forecast steps around now, instead of using the value from the start of the hour. Wind direction takes the shortest way around the compass.
- Entities refresh every 5 minutes from the forecast already in memory. DMI is still only polled every 30 minutes.
- Icons for cloud cover, lightning probability, precipitation and model run. The condition sensor's icon follows the weather.

### Changed
- Sensible display precision on all sensors (for example, humidity and cloud cover as whole numbers).
- Wind speed and wind gust default to m/s, DMI's unit. Existing entities keep the unit they already have. Change it in the entity settings if needed.
- Requires `pydmi-weather==0.2.0`.

## [0.1.0] - 2026-11-09

### Added
- First release.
- Weather entity with current conditions and hourly and daily forecasts from DMI's HARMONIE DINI model.
- Sensors for temperature, humidity, pressure, wind speed, gust and bearing, precipitation next hour, cloud cover, solar radiation, condition and model run. Dew point, visibility and lightning probability are included but disabled by default.
- UI config flow with a map picker, defaulting to the Home Assistant home location.
- English and Danish translations.
- DMI brand assets and attribution (CC BY 4.0) on all entities.
- Release workflow that attaches `dmi_weather.zip` to each GitHub release, and CI for hassfest, Marketplace validation, tests and Ruff.

[Unreleased]: https://github.com/briis/ha-dmi-weather/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/briis/ha-dmi-weather/compare/v0.4.2...v0.5.0
[0.4.2]: https://github.com/briis/ha-dmi-weather/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/briis/ha-dmi-weather/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/briis/ha-dmi-weather/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/briis/ha-dmi-weather/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/briis/ha-dmi-weather/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/briis/ha-dmi-weather/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/briis/ha-dmi-weather/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/briis/ha-dmi-weather/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/briis/ha-dmi-weather/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/briis/ha-dmi-weather/releases/tag/v0.1.0
