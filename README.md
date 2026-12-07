# DK Offshore Watch

**At what wave height do the crew boats of Danish offshore wind farms stay in port?** And on how many days a month is that height not exceeded at each farm? This project measures it with public data only: ship positions (AIS) from the Danish Maritime Authority, wave data and the Danish wind farm register.

[![Tests](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml)

**Website:** [tomasz-grzeskowiak.github.io/dk-offshore-watch](https://tomasz-grzeskowiak.github.io/dk-offshore-watch/)

Sister project: [Danish Power Watch](https://github.com/tomasz-grzeskowiak/dk-power-watch), which forecasts when Danish electricity is cleanest and cheapest.

## What we studied, why and how

**The question.** Technicians reach offshore turbines on crew transfer vessels (CTVs), boats of 15–40 m that go out in the morning and come back in the evening. We measured at what wave height these boats stop going out, and how many workable days that leaves each farm.

**Why.** Turbines need service all year. In high waves the step from the boat to the turbine is not safe, so the work waits, and a turbine that waits for a repair produces nothing. Planners use a wave limit from the research literature, about 1.5 m for CTVs ([Petersen et al. 2026](https://arxiv.org/abs/2602.08787)). We check that limit against what the boats actually did.

**How.**

1. **Ship positions:** every AIS position the Danish Maritime Authority received in 2025, one file per day, filtered to Horns Rev I–III in the North Sea: 13.9 million positions.
2. **Visits:** a vessel inside a farm (its boundary plus 500 m) for at least 15 minutes. The vessel class comes from its length: CTV 15–40 m, SOV 45–120 m.
3. **Waves:** the significant wave height at each farm, every hour, from the Météo-France wave model via Open-Meteo, averaged over the working day.
4. **Compare:** for each of the 365 days, the share of the area's CTVs that went out, against the waves. An S-shaped curve fitted to all days gives the limit: the wave height where the share out falls to half of its calm-weather level.
5. **Check:** workable days for all 18 Danish offshore farms from the waves of 2022–2025, and a test on four later months of how well the limit predicts the next day.

**What we found.**

- The share of CTVs out halves at a mean wave height of **1.46 m** (95 % interval 1.41–1.50 m): the 1.5 m limit from the literature holds in practice.
- The limit hardly changes with the season (1.40–1.66 m), but the amount of work does: in calm weather 52 % of the boats went out in winter and 83 % in summer.
- The North Sea farms are workable on about a third of the days in winter and three quarters from April to August; the farms in the inner Danish waters almost every day.
- The wave height alone predicts the day: on September–December, which it had not seen, the wave curve was off by 0.6 boats a day, against 1.6 for "same as yesterday".

> **Status:** steps B1–B7 of the [roadmap](ROADMAP.md) are done for one area, Horns Rev, and the year 2025. More areas would be the next step.

## Scope and privacy

- **Public data and public knowledge only.** Every threshold or assumption has a public source or is computed from the data.
- **Vessels are analysed by wind farm and vessel class only** (`CTV`, `SOV`, `other`, from the vessel's length). The project does not compare service companies, ship owners or operators. Turbine makers and farm owners appear in the farm dictionary as public metadata with a source, but are not a dimension of the analysis.
- **Only aggregated data is published.** This repository and its website hold counts per farm, vessel class and time. No MMSI numbers, vessel names or single tracks. Raw AIS data is processed locally and never committed; a test fails if a committed data file has a column that identifies a vessel ([`dkoffshore/privacy.py`](dkoffshore/privacy.py)).

## Data

| Source | What | Licence / terms |
|---|---|---|
| Danish Energy Agency (Energistyrelsen), [Stamdataregister for vindkraftanlæg](https://ens.dk/analyser-og-statistik/data-oversigt-over-energisektoren), file "Vinddata" | Every turbine: capacity, grid connection date, maker, position | Published openly; the source page names no licence and says users are responsible for their use of the data |
| [EMODnet Human Activities](https://emodnet.ec.europa.eu/en/human-activities), WFS layer `emodnet:windfarmspoly` | Wind farm names and boundaries (polygons) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Open-Meteo](https://open-meteo.com/), Marine API (model MeteoFrance MFWAM) and Historical Weather API (model ECMWF IFS) | Hourly waves and wind per farm | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); the free API is for non-commercial use |
| Danish Maritime Authority, [historical AIS data](https://www.dma.dk/safety-at-sea/navigational-information/ais-data) (daily CSV files from [aisdata.ais.dk](http://aisdata.ais.dk/)) | Vessel positions (processed locally, only aggregates published) | Free reuse under the Danish act on the reuse of public sector information; see [DMA's AIS data policy](https://www.dma.dk/safety-at-sea/navigational-information/ais-data/ais-data-management-policy) |
| Energinet, Energi Data Service (optional) | Offshore wind production | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

Wind farm boundaries: this data was downloaded from the EMODnet Portal (https://emodnet.ec.europa.eu/en/). The data originator is CETMAR.

Weather data by [Open-Meteo.com](https://open-meteo.com/). Waves: MeteoFrance MFWAM, generated using E.U. Copernicus Marine Service Information ([doi:10.48670/moi-00017](https://doi.org/10.48670/moi-00017)). Wind: ECMWF IFS ([ECMWF](https://www.ecmwf.int/), CC BY 4.0).

## Wind farm dictionary

[`data/farms.csv`](data/farms.csv) lists the 18 Danish offshore wind farms that have turbines in service: 735 turbines and 3,695 MW in the register of October 2026. [`data/farms.geojson`](data/farms.geojson) has their boundaries.

How it is built (`python -m dkoffshore.farms`):

1. Take every turbine of the register that is offshore (placement `HAV`) and still in service. Convert its position from UTM zone 32N (EPSG:25832) to WGS84 with `pyproj`.
2. Take the EMODnet polygons of farms in production or under construction. Planned areas are left out.
3. A turbine belongs to the nearest polygon if it lies inside it or less than 500 m outside it. All 735 turbines find a farm.
4. Per farm: the number of turbines, capacity and grid connection dates come from the register, the name and boundary from EMODnet. The centre is the mean turbine position. The bounding box covers both the polygon and the turbines.

| Column | Meaning |
|---|---|
| `farm_id`, `name` | Short id and name (EMODnet's name, with æ/ø/å restored) |
| `n_turbines`, `capacity_mw` | Turbines in service and their total capacity, from the register |
| `first_grid_date`, `last_grid_date` | First and last turbine connected to the grid |
| `centre_lat`, `centre_lon` | Mean turbine position, WGS84 |
| `bbox_*` | Bounding box of the farm, WGS84 |
| `area_km2` | Area of the EMODnet polygon |
| `turbine_make` | Turbine maker as written in the register: public metadata, not used in the analysis |
| `turbine_source_url`, `boundary_source_url` | Where the data comes from |

The register's capacity can differ from EMODnet's (Thor: 1,058 MW in the register, 1,008 MW in EMODnet); the register is used. Farm owners are not included: none of the sources above has them.

## Weather per farm

[`data/weather/<farm_id>/`](data/weather) holds hourly waves and wind at the centre of each farm, one CSV file per month, in UTC, for the complete years 2022–2025 (`python -m dkoffshore.weather`).

| Column | Meaning | Source |
|---|---|---|
| `wave_height_m` | Significant wave height of all waves | Marine API, MFWAM |
| `wave_period_s`, `wave_direction_deg` | Mean wave period; direction the waves come from | Marine API, MFWAM |
| `wind_wave_height_m`, `swell_wave_height_m` | Height of the local wind sea and of the swell | Marine API, MFWAM |
| `wind_speed_10m_ms`, `wind_speed_100m_ms` | Wind speed at 10 m and 100 m, m/s | Historical Weather API, ECMWF IFS |
| `wind_direction_10m_deg`, `wind_gusts_10m_ms` | Wind direction and gusts at 10 m | Historical Weather API, ECMWF IFS |

Choices:

- **One model per variable for the whole period.** MFWAM for waves (about 8 km, available from October 2021) and ECMWF IFS for wind (9 km, available from 2017). Open-Meteo's default "best match" would switch models over time.
- **Sea grid cells.** By default the Historical Weather API prefers a grid cell on land. For coastal farms that cell is up to 19 km inland and gives about 2 m/s less wind at 10 m. All requests use `cell_selection=sea`. [`data/weather/grid_cells.csv`](data/weather/grid_cells.csv) records the cell used for each farm and its distance from the farm centre (0.7–8.3 km).
- **The fixed period 2022–2025**, so findings do not move when new data comes in.

Limitations:

- MFWAM runs in 3-hour steps; Open-Meteo interpolates to hours. MFWAM has no peak wave period.
- One day of mean wave period is missing (31 October 2023). There are no other gaps.
- Rønland and Nissum Bredning lie in a shallow fjord (Nissum Bredning). The wave model's nearest sea cell gives waves like those in the open North Sea (mean 1.1 m), which is not plausible there; their wave data is not reliable.

## Ship positions (AIS)

The Danish Maritime Authority publishes every AIS position received by its shore stations as one zip file per day (about 0.7 GB; the CSV inside is about 4 GB and 29 million rows). Since March 2024 there are daily files; earlier years come as monthly files of 15–21 GB.

`python -m dkoffshore.ais` processes one day at a time: download, unpack, keep with one DuckDB SQL query only the ships (AIS class A and B) inside the bounding box of an area, write Parquet, and delete the zip and the CSV. The first area is **Horns Rev** (Horns Rev I, II and III together, as they lie next to each other), with a margin of 0.02°.

**Privacy:** vessel names, call signs, IMO numbers and destinations are dropped during the filtering, even in the local files. The MMSI number is kept locally in `data/raw/ais/`, which git ignores, because step B4 needs it to follow one vessel through a visit. Nothing from these files is published except counts per farm, vessel class and day. This follows DMA's condition that data must not be combined in a way that makes persons identifiable.

Year 2025, all 365 days (about 240 GB downloaded, 219 MB kept): 13.9 million positions of 742 vessels. A first month, September 2025, was processed first to test the method.

Limitations:

- The CSV timestamps have no time zone; DMA's file description does not state one. They are treated as UTC: each daily file runs from 00:00 to 23:59.
- DMA keeps the historical files online as open data "for a limited period of time", so a full re-run may not be possible forever.

## Vessel visits

`python -m dkoffshore.visits` turns the positions into visits and publishes daily counts.

- **Farm zone:** the EMODnet boundary plus 500 m.
- **Visit:** positions of one vessel in one farm zone with no gap over 60 minutes, lasting at least 15 minutes. Shorter stays are ships passing through.
- **Vessel class** from the length in AIS, with ranges from public sources:
  - **CTV** (crew transfer vessel), 15–40 m. Typical CTVs are 18 to just over 30 m, most of them 24–27 m ([BMT](https://www.bmt.org/industries/specialised-ship-design/offshore-energy/); [4C Offshore, "Assessment of Trends in the European CTV Market", 2019](https://infrastructure.planninginspectorate.gov.uk/wp-content/ipc/uploads/projects/TR010023/TR010023-000932-Associated%20British%20Ports%20-%20Annex%205%20-%20Assessment%20of%20Trends%20in%20the%20European%20CTV%20Market,%204C%20Offshore%20Limited%20(5%20April%202019).pdf)).
  - **SOV** (service operation vessel), 45–120 m. Typically about 80 m; small walk-to-work designs are 47–60 m ([Spinergie in Offshore Magazine](https://www.offshore-mag.com/what-is/article/55358483/spinergie-what-is-an-sov); [Damen SOV 6017](https://damen.com/vessels/offshore/service-operation-vessels/sov-6017-walk-to-work-vessel); [Ulstein SX250](https://ulstein.com/vessels/csov-sov-vessel/sx250)).
  - **other:** everything else, and vessels whose AIS ship type rules out wind farm service (fishing, sailing, pleasure, search and rescue, military, ...).

  In 2025 the CTVs that visited Horns Rev were 18–33 m long and the SOVs 53–93 m.

**What is published** ([`data/aggregates/visits_daily.csv`](data/aggregates/visits_daily.csv)): per day, **area** (Horns Rev I–III together) and service class (CTV, SOV), the number of vessels with a visit, the number of visits, the hours spent in the farm zones, and `fleet_size_month`, the number of different vessels of that class in the area that month. Days without any visit are included with zeros.

Rules, because a farm is served by only a few vessels:

- Counts are published per area, not per farm. At Horns Rev each crew transfer vessel works at one farm, so a count per farm would describe one to three vessels.
- A class is published for a month only if at least 3 different vessels of that class visited the area. In 2025 that is true for CTVs in every month (4–9 vessels) but for SOVs only in April (3 vessels).
- The class "other" and a total over all classes are never published: the total minus the CTV count would reveal the rest.
- A test checks that every published row covers at least 3 vessels.

## Weather windows

`python -m dkoffshore.windows` asks: **at what wave height do crew transfer vessels stop going out?** It uses only the published daily counts and the weather.

- **Working hours** come from the visits: CTVs make day trips. The window runs from the 10th percentile of the hour a vessel-day starts to the 90th percentile of the hour it ends: 05:00–17:00 UTC. The daily weather is the mean (and maximum) over these hours, averaged over the three Horns Rev farms.
- **Share of the fleet out** on a day = CTVs with a visit / CTVs seen in the area that month.
- **Threshold from the data:** an S-shaped (logistic) curve of the share out against the daytime mean significant wave height (Hs), fitted by maximum likelihood with one observation per vessel and day. The curve has a **ceiling**, the share out in calm weather, because there is not always work for the whole fleet: in winter only about half of the CTVs go out even on calm days. Without the ceiling, less work would look like a lower wave limit. The limit `hs50` is the wave height where the share out falls to half of the ceiling. A bootstrap over days (1000 draws) gives a 95 % interval. The fit is repeated for each season.
- **Public limit for comparison:** [Petersen et al. (2026)](https://arxiv.org/abs/2602.08787) study access limits on Hs "from common crew transfer vessels (CTVs) to large service operation vessels (SOVs)", 1.5 m for CTVs.

**Result, 2025 (365 days, 2465 vessel-days, 4–9 CTVs a month):**

- In calm weather about **73 %** of the CTV fleet went out. The share falls to half of that at a daytime mean Hs of **1.46 m** (95 % interval 1.41–1.50 m), in agreement with the public CTV limit of 1.5 m. With the daytime maximum instead of the mean the limit is 1.64 m.
- Above a mean Hs of 1.75 m almost no CTV went out: 5 of 557 possible vessel-days.
- The wave limit hardly changes with the season, but the amount of work does:

  | Season | Days | Out in calm weather | Wave limit | 95 % interval |
  |---|---:|---:|---:|---:|
  | Winter (Dec–Feb) | 90 | 52 % | 1.66 m | 1.50–1.73 m |
  | Spring (Mar–May) | 92 | 69 % | 1.47 m | 1.38–1.54 m |
  | Summer (Jun–Aug) | 92 | 83 % | 1.40 m | 1.31–1.47 m |
  | Autumn (Sep–Nov) | 91 | 82 % | 1.44 m | 1.34–1.51 m |

![Share of CTVs out vs. wave height](reports/figures/ctv_share_vs_wave_height.png)

**Workable days per farm.** With that threshold and the waves of 2022–2025, the share of days per calendar month with a daytime mean Hs below it ([`data/aggregates/workable_days_monthly.csv`](data/aggregates/workable_days_monthly.csv), also for the 1.5 m limit). The North Sea farms (Horns Rev, Thor, Vesterhav) are workable on a quarter to a third of the days in January and on about three quarters from April to August. Farms in the inner Danish waters are almost always workable for a CTV. Rønland and Nissum Bredning are left out: the wave model does not resolve the fjord.

![Workable days per farm and month](reports/figures/workable_days_by_month.png)

Limitations:

- One area and one year. Demand also changes the number of vessels out (planned campaigns, breakdowns, crew rotations); the ceiling of the curve takes only the seasonal part of that into account.
- The modelled weather of the day is used, not the forecast the crews decided on.
- The wave model has a grid of about 9 km and no data on the exact transfer spot.
- The threshold is for CTVs. SOVs work in much higher waves; at Horns Rev fewer than 3 were seen in most months, so they are not analysed.

The numbers are in [`reports/weather_windows.json`](reports/weather_windows.json) and per wave-height bin in [`data/aggregates/ctv_activity_by_wave_height.csv`](data/aggregates/ctv_activity_by_wave_height.csv).

## Next-day forecast

`python -m dkoffshore.forecast --test-from 2025-09-01` asks: **how many CTVs will go out tomorrow?** All methods learn from January–August 2025 and are tested on September–December 2025, which they have not seen (a split by time, never at random).

| Method | Mean error, vessels per day | "Most of the fleet goes out": right on |
|---|---:|---:|
| Same as yesterday | 1.58 | 66 % |
| Wave limit: the calm-weather share goes out below 1.45 m, nobody above | 0.62 | 91 % |
| Wave curve (the curve of the weather windows, fitted on January–August) | **0.61** | **92 %** |
| Model with more inputs: waves, wind, hours of daylight, weekend, yesterday | 0.92 | 78 % |

The wave height alone does the work: the simple wave curve beats "same as yesterday" by more than half and is not beaten by the model with more inputs, which predicts too few vessels in the test months (1.5 a day on average, against 1.9 that went out). The weather of each test day is the modelled weather of that day, not a forecast made the evening before, so these errors are a best case. Results: [`reports/forecast.json`](reports/forecast.json).

## Website

[`site/index.html`](site/index.html) is a single static page for GitHub Pages, in the same style as Danish Power Watch: the wave limit (also per season), the vessels out day by day next to the waves, the workable days per farm and the next-day test, in light and dark mode. It reads one file, `site/data/offshore.json`, built by `python -m dkoffshore.site` from the published aggregates only. The workflow [`pages.yml`](.github/workflows/pages.yml) publishes the `site/` folder. The privacy test also checks the site data for vessel identifiers.

## Run locally

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest                                   # offline tests
python -m dkoffshore.farms --download    # fetch the register and the boundaries, build data/farms.*
python -m dkoffshore.weather             # waves and wind for every farm, 2022-2025 (about 10 minutes)
python -m dkoffshore.ais --area horns-rev --start 2025-01-01 --end 2026-01-01   # about 240 GB download, about 5 hours
python -m dkoffshore.visits --area horns-rev   # visits (local) and data/aggregates/visits_daily.csv
python -m dkoffshore.windows --area horns-rev  # wave threshold, workable days, reports/
python -m dkoffshore.forecast --test-from 2025-09-01   # next-day test, reports/forecast.json
python -m dkoffshore.site                      # site/data/offshore.json for the website
python -m http.server 8000 --directory site    # open http://localhost:8000
```

macOS / Linux: `source .venv/bin/activate` instead of the second line. Python 3.14.

## Project structure

```
dkoffshore/       download and process the data
  ais.py          AIS positions near a farm area, DMA daily files -> Parquet (local only)
  api.py          HTTP client with retries on HTTP 429 and server errors
  farms.py        wind farm dictionary: python -m dkoffshore.farms
  forecast.py     next-day model against simple baselines
  privacy.py      check that committed data has no vessel identifiers
  site.py         data file of the website
  store.py        monthly CSV files of hourly data
  visits.py       vessel visits, vessel class and the published daily counts
  weather.py      waves and wind per farm: python -m dkoffshore.weather
  windows.py      weather windows: wave threshold and workable days
data/             farm dictionary, weather and aggregated data, committed
data/raw/         raw downloads, local only (git ignores it)
reports/          results (JSON) and figures
site/             the website (GitHub Pages)
tests/            offline tests
.github/workflows tests and website
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
