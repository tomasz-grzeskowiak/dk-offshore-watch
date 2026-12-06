# DK Offshore Watch

**How does the weather affect work at Danish offshore wind farms?** When do service vessels go out to the farms, at what wave height do they stop going, and how does that change through the year? This project answers these questions with public data only: wind farm registers, weather and wave data, and ship positions (AIS) from the Danish Maritime Authority.

> **Status: work in progress.** Step B1 of the [roadmap](ROADMAP.md) is done: repository skeleton and the wind farm dictionary. Next: weather per farm.

[![Tests](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml)

Sister project: [Danish Power Watch](https://github.com/tomasz-grzeskowiak/dk-power-watch), which forecasts when Danish electricity is cleanest and cheapest.

## Scope and privacy

- **Public data and public knowledge only.** Every threshold or assumption has a public source or is computed from the data.
- **Vessels are analysed by wind farm and vessel class only** (`CTV`, `SOV`, `other`, from the vessel's length). The project does not compare service companies, ship owners or operators. Turbine makers and farm owners appear in the farm dictionary as public metadata with a source, but are not a dimension of the analysis.
- **Only aggregated data is published.** This repository and its website hold counts per farm, vessel class and time. No MMSI numbers, vessel names or single tracks. Raw AIS data is processed locally and never committed; a test fails if a committed data file has a column that identifies a vessel ([`dkoffshore/privacy.py`](dkoffshore/privacy.py)).

## Data

| Source | What | Licence / terms |
|---|---|---|
| Danish Energy Agency (Energistyrelsen), [Stamdataregister for vindkraftanlæg](https://ens.dk/analyser-og-statistik/data-oversigt-over-energisektoren), file "Vinddata" | Every turbine: capacity, grid connection date, maker, position | Published openly; the source page names no licence and says users are responsible for their use of the data |
| [EMODnet Human Activities](https://emodnet.ec.europa.eu/en/human-activities), WFS layer `emodnet:windfarmspoly` | Wind farm names and boundaries (polygons) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Open-Meteo, Marine API and Historical Weather API | Hourly wave height and wind per farm | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), non-commercial use |
| Danish Maritime Authority, historical AIS data | Vessel positions (processed locally, only aggregates published) | Conditions for the use of Danish public data |
| Energinet, Energi Data Service (optional) | Offshore wind production | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

Wind farm boundaries: this data was downloaded from the EMODnet Portal (https://emodnet.ec.europa.eu/en/). The data originator is CETMAR.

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

## Run locally

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest                                   # offline tests
python -m dkoffshore.farms --download    # fetch the register and the boundaries, build data/farms.*
```

macOS / Linux: `source .venv/bin/activate` instead of the second line. Python 3.14.

## Project structure

```
dkoffshore/       download and process the data
  api.py          HTTP client with retries on HTTP 429 and server errors
  farms.py        wind farm dictionary: python -m dkoffshore.farms
  privacy.py      check that committed data has no vessel identifiers
data/             farm dictionary and aggregated data, committed
data/raw/         raw downloads, local only (git ignores it)
tests/            offline tests
.github/workflows tests
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
