# DK Offshore Watch

**How does the weather affect work at Danish offshore wind farms?** When do service vessels go out to the farms, at what wave height do they stop going, and how does that change through the year? This project answers these questions with public data only: wind farm registers, weather and wave data, and ship positions (AIS) from the Danish Maritime Authority.

> **Status: work in progress.** Step B1 of the [roadmap](ROADMAP.md): repository skeleton and the wind farm dictionary.

[![Tests](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml)

Sister project: [Danish Power Watch](https://github.com/tomasz-grzeskowiak/dk-power-watch), which forecasts when Danish electricity is cleanest and cheapest.

## Scope and privacy

- **Public data and public knowledge only.** Every threshold or assumption has a public source or is computed from the data.
- **Vessels are analysed by wind farm and vessel class only** (`CTV`, `SOV`, `other`, from the vessel's length). The project does not compare service companies, ship owners or operators. Turbine makers and farm owners appear in the farm dictionary as public metadata with a source, but are not a dimension of the analysis.
- **Only aggregated data is published.** This repository and its website hold counts per farm, vessel class and time. No MMSI numbers, vessel names or single tracks. Raw AIS data is processed locally and never committed; a test fails if a committed data file has a column that identifies a vessel ([`dkoffshore/privacy.py`](dkoffshore/privacy.py)).

## Data

| Source | What | Licence / terms |
|---|---|---|
| Danish Energy Agency (Energistyrelsen), Stamdataregister for vindkraftanlæg | Turbines and farms: capacity, year, position | Danish public data; checked when the dataset is added |
| EMODnet Human Activities, WFS layer `emodnet:windfarmspoly` | Wind farm boundaries (polygons) | Checked when the dataset is added |
| Open-Meteo, Marine API and Historical Weather API | Hourly wave height and wind per farm | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), non-commercial use |
| Danish Maritime Authority, historical AIS data | Vessel positions (processed locally, only aggregates published) | Conditions for the use of Danish public data |
| Energinet, Energi Data Service (optional) | Offshore wind production | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

## Run locally

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

macOS / Linux: `source .venv/bin/activate` instead of the second line. Python 3.14.

## Project structure

```
dkoffshore/       download and process the data
  api.py          HTTP client with retries on HTTP 429 and server errors
  privacy.py      check that committed data has no vessel identifiers
data/             aggregated data, committed
data/raw/         raw downloads, local only (git ignores it)
tests/            offline tests
.github/workflows tests
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
