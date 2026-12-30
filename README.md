# <img src="https://raw.githubusercontent.com/briis/ha-dmi-weather/main/custom_components/dmi_weather/brand/icon.png" alt="DMI" width="40" height="40" align="absmiddle"> DMI Weather for Home Assistant

A Home Assistant integration that adds a **weather entity** and **sensors** with forecast data
from DMI (Danmarks Meteorologiske Institut). The data comes from DMI's free
[Open Data API](https://www.dmi.dk/friedata), via the [`pydmi-weather`](https://pypi.org/project/pydmi-weather/) library.

- HARMONIE DINI model: ~2 km grid, hourly steps, ~60 hours ahead, new run every 3 hours
- No API key needed
- Hourly and daily forecasts in the weather entity
- Current conditions measured at the nearest DMI weather stations
- Lightning strikes near you
- Separate sensors for the current hour, so DMI can be compared with your own weather station
- UI setup with a map picker
- Rain radar with an animated map and minutes until rain (Denmark and nearby)
- Radar card for dashboards, with play/pause, a timeline and zoom
- English and Danish translations

> Data: DMI, licensed [CC BY 4.0](https://www.dmi.dk/friedata/dokumentation/terms-of-use).
> All entities carry the required attribution.
>
> This is a community integration and is not made or endorsed by DMI. The DMI logo is
> used as the integration's icon to show where the data comes from.

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (Home Assistant 2026.11 and later)

DMI Weather is not in the Marketplace catalog yet, so add it as a custom repository:

1. Go to **Settings → Marketplace** and select **Add from link** (upper-right corner).
2. Enter `briis/ha-dmi-weather` and confirm. Adding a custom repository needs a GitHub connection;
   the dialog asks you to connect if you have not already.
3. Download **DMI Weather** and restart Home Assistant.
4. **Settings → Devices & services → Add integration → DMI Weather**.

On Home Assistant 2026.1–2026.10, add the same link as a custom repository (type *Integration*) in HACS.

### Manual

Copy `custom_components/dmi_weather` to `<config>/custom_components/` and restart.

<!-- ha-marketplace:exclude-end -->

## Configuration

Pick a name and a location on the map. The location defaults to your Home Assistant home location. It must be
inside DMI's HARMONIE DINI model area (Northwestern Europe). Add the integration more than once to get forecasts
for several places.

### Settings

The second setup step (and later the integration's **Configure** button) has:

| Setting | Default | |
|---|---|---|
| Address on dmi.dk | nearest place | Link for the device's **Visit** button (see below) |
| Forecast and weather entity | on | The weather entity and the forecast sensors, every 30 minutes |
| Observations from DMI weather stations | on | Measured current values, every 10 minutes |
| Max station distance for the weather entity | 50 km | 0–50 km. Farther stations are ignored by the weather entity, which uses the forecast instead. 0 = forecast only |
| Lightning near the location | on | Strikes within the radius, every 5 minutes |
| Lightning radius | 50 km | 10–300 km |
| Rain radar | on | Radar map and rain sensors, every 5 minutes |
| Radar map radius | 100 km | 25–150 km. Only the map, not the sensors |
| Radar history | 2 hours | 1–6 hours. How far back the map and the card go |

Turn off what you don't need. Its entities are then removed and nothing is requested from DMI for it. At least one
of forecast, observations, lightning and radar must be on.

**Only the rain radar?** If you already have another weather integration, turn everything off except **Rain radar**.
You then get the radar map, the radar card and the rain sensors that belong to the radar.

### Link to dmi.dk

The device's **Visit** button opens your location on dmi.dk, which also has DMI's longer
forecast. During setup, the link is filled in with the nearest place (for example
`https://www.dmi.dk/lokation/show/DK/2620997/Gundsømagle`). To use another place, find it on
dmi.dk and paste its address. You can change it later under the integration's **Configure**
button. Leave it empty to use the nearest place.

The nearest place is found offline, from a bundled list of Danish, Faroese and Greenlandic places
with at least 500 inhabitants, from [GeoNames](https://www.geonames.org)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Outside those countries, the button
opens dmi.dk's front page.

## Entities

| Entity | Notes |
|---|---|
| `weather.<name>` | Current conditions **measured** at the nearest DMI stations (see below), with the forecast as a fallback for anything not measured; plus hourly and daily forecasts |
| Temperature, Humidity, Pressure | |
| Wind speed, Wind gust, Wind bearing | Bearing is where the wind comes *from* |
| Precipitation next hour | mm expected during the current hour |
| Chance of precipitation | Chance (%) of at least 0.1 mm during the current hour, from DMI's ensemble forecast. Also in the hourly and daily forecasts. |
| Cloud cover, Solar radiation | Solar radiation is the instantaneous flux in W/m² |
| Condition | Derived weather condition (DMI's API has no weather symbol) |
| Model run | Diagnostic: start time of the HARMONIE run in use |
| Dew point, Visibility, Lightning probability | Disabled by default |

The sensors above are **model forecasts for the nearest 2 km grid point** (current hour), not
measurements.

### Observed values

For each measurement, the nearest active DMI weather station (Synop, within 50 km) that measures
it is used. Near Roskilde, for example, temperature, wind, pressure, precipitation and cloud cover
come from Roskilde Lufthavn, and solar radiation from Sjælsmark. Stations report every 10 minutes.

| Sensor | Notes |
|---|---|
| Observed temperature, humidity, pressure | Pressure at sea level |
| Observed wind speed, wind gust, wind bearing | Speed: 10-minute mean. Gust: highest in the last 10 minutes |
| Observed precipitation 10 min, 1 hour | |
| Observed cloud cover, solar radiation | |
| Observed dew point, visibility, sunshine 10 min | Disabled by default |

Each observed sensor has the attributes `station`, `station_id`, `distance_km` and `observed` (time of
the measurement). A value older than one hour shows as unavailable. If there is no station within
50 km, the observed sensors are not created and the weather entity uses the forecast.

The weather entity only uses a measurement if its station is within **Max station distance for the
weather entity**. The nearest station can be 15–20 km away and have different weather: on a clear
night an airport station can be several degrees colder than a place under low cloud, and its cloud
cover can make the condition *sunny* under an overcast sky. If that happens where you live, set the
distance below the station's `distance_km` and the weather entity uses the forecast for your
location. The observed sensors always show the nearest station.

The weather entity's **condition** is derived from what is measured right now (precipitation in the
last 10 minutes, cloud cover, visibility, wind), with the forecast filling any gaps.

### Lightning

| Sensor | Notes |
|---|---|
| Lightning strikes last hour | Within the radius |
| Lightning strikes last 10 min | Disabled by default |
| Nearest lightning strike | Distance in km to the nearest strike in the last hour. Attributes: direction (`bearing_deg`, 0 = north), time, current (kA) |
| Last lightning strike | Time of the most recent strike. Attributes: distance, direction, current |

A strike within 20 km in the last 15 minutes sets the weather entity's condition to *lightning* (or
*lightning-rainy* if it is raining).

### Rain radar

Every 10 minutes DMI publishes a picture from all its radars, with 500 m between the points.

| Entity | Notes |
|---|---|
| Rain radar (image) | Animated map around the location: the last hours (see **Radar history**), then the next hour (orange time). The ring is your location |
| Rain expected in | Minutes until rain, up to 2 hours ahead. 0 = raining, or due now. Unknown = no rain in sight, or the motion is not clear. Attribute `expected_at` |
| Rain rate (radar) | mm/h at the location (mean of 1.5 × 1.5 km) |
| Nearest rain | Distance in km, up to 100 km. 0 = raining. Attribute `bearing_deg` (0 = north) |
| Rain speed | How fast the rain moves, in km/h. Attribute `from_deg`: where it comes from. Disabled by default |

The sensors have the attribute `observed`: the time of the radar picture, normally 7–17 minutes ago.
If DMI's newest picture is more than 45 minutes old, the radar entities are unavailable.

#### Radar card

The integration comes with its own card. Edit a dashboard, choose **Add card**, then **By card**, and search for **DMI Radar**.
If it isn't there right after installing, reload the page (in the app: close it and open it again).

- Play and pause, and a timeline to go to any picture. The orange part is the next hour.
- Zoom with the buttons, two fingers, a double-click, or Ctrl/Cmd and the mouse wheel. Move the map with the
  mouse or two fingers. The round button goes back to your location.

```yaml
type: custom:dmi-radar-card
entity: image.dmi_rain_radar
title: Rain radar   # optional
radius: 75          # optional, km at start (10-200). Default: the radius in the settings
autoplay: true      # optional
```

The pictures come from your own Home Assistant, and the map is included, so no map service is used.
If your dashboards are in YAML mode the card is also loaded by itself.

Without the card, the image entity in a **Picture** card shows the same animation, but it can't be paused.

After a restart, or when **Radar history** is changed, older pictures are fetched a few at a time.
3 hours of history takes about a minute, 6 hours two to three minutes.

A notification before the rain arrives:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.dmi_rain_expected_in
    below: 20
actions:
  - action: notify.notify
    data:
      message: "Rain in about {{ states('sensor.dmi_rain_expected_in') | int }} minutes"
```

Good to know:

- The next hour assumes that the rain keeps moving the same way. Showers that form or fade on the way are not
  predicted.
- Radar shows drizzle and light rain weaker than it is, so the rain rate is often below what a rain gauge measures.
- Masts and wind turbines can look like rain. They are ignored once the integration has about 3 hours of radar
  pictures, which it collects during the first 10-15 minutes after a restart.
- The radars reach Denmark, southern Sweden and northern Germany. Far outside, the entities are not created.

## Limitations: forecast length

The forecast covers **about 60 hours (2½ days)**. That is the full length of DMI's HARMONIE DINI model,
and nothing in the integration can extend it.

- The **daily forecast** shows today plus the next two days. Later days with fewer than 12 hourly steps
  are left out, so a partial day does not show a misleading high or low. The last day often ends in the
  afternoon or evening.
- The **hourly forecast** ends when the model run ends, typically 50–60 hours ahead depending on how old
  the current run is.
- The **7–10 day forecast on dmi.dk** comes from ECMWF's global model, which is **not** part of DMI's free
  Open Data. It is therefore not available here.

If you need a longer forecast, combine this integration with another weather integration for days 3 and
onwards. Keep DMI for the next 2½ days, where its 2 km model is at its best.

## When DMI is busy (HTTP 429)

DMI's free forecast service is sometimes overloaded, often for a few minutes at a time. It then answers
*"Server is busy. Please try again later."* (HTTP 429). This normally comes from DMI's servers, not from your
installation or how often you restart.

- **Right after a restart or installation** the integration can show *Failed setup, will retry* and
  *DMI rate limit reached*. All its entities, including the radar, are unavailable until DMI answers. Home Assistant
  keeps trying by itself, so there is nothing to do but wait. With **Forecast and weather entity** turned off, the
  other data does not wait for the forecast service.
- **While it is running** you normally don't notice: the last forecast is kept for up to 6 hours.

## Being kind to the free API

The integration polls the forecast every 30 minutes, the observations every 10 minutes (one request per station, normally two stations, plus the station list once a day) and lightning every 5 minutes. The radar is checked every 5 minutes, and a new picture (about 0.12 MB) is downloaded every 10 minutes; a longer history only means more pictures after a restart. Observations, lightning and radar can be turned off. The model only updates every 3 hours, and DMI's fair use limit is shared
by everyone. When DMI answers with HTTP 429, the library backs off and keeps serving the last forecast.

## Credits

The radar map is drawn from [Natural Earth](https://www.naturalearthdata.com) (public domain) and uses the
[Noto Sans](https://fonts.google.com/noto) font (SIL Open Font License 1.1).

<!-- ha-marketplace:exclude-start -->
## Development

```bash
pip install -r requirements_test.txt
pytest
```
<!-- ha-marketplace:exclude-end -->
