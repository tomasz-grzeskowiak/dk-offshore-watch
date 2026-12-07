# DK Offshore Watch

**At what wave height do the crew boats of Danish offshore wind farms stay in port?** And on how many days a month is that height not exceeded at each farm? This project measures it from public data only: a year of ship positions (AIS) from the Danish Maritime Authority, hourly wave data and the Danish wind farm register.

**Website: [tomasz-grzeskowiak.github.io/dk-offshore-watch](https://tomasz-grzeskowiak.github.io/dk-offshore-watch/)**

[![Tests](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml)
[![Website](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/pages.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/pages.yml)

Sister project: [Danish Power Watch](https://github.com/tomasz-grzeskowiak/dk-power-watch) ([website](https://tomasz-grzeskowiak.github.io/dk-power-watch/)), which forecasts when Danish electricity is cleanest and cheapest.

![The answer at the top of the website: crew boats stay in port above 1.46 m waves](docs/screenshots/dashboard.png)

## In short

- At Horns Rev in 2025 the share of crew transfer vessels (CTVs) that went out **halved at a mean wave height of 1.46 m** over the working day (95 % interval 1.41–1.50 m). The 1.5 m limit for CTVs in the research literature holds in practice.
- The limit hardly changes with the season (1.40–1.66 m). The amount of work does: on calm days 52 % of the boats went out in winter and 83 % in summer.
- The North Sea farms are workable on about a third of the days in winter and on three quarters from April to August. The farms in the inner Danish waters are workable almost every day.
- The wave height alone predicts the day: on four months it had not seen, a curve of the wave height was off by 0.6 boats a day, against 1.6 for "same as yesterday".

## Why

Turbines need service all year. Most visits are made by **crew transfer vessels**, boats of 15–40 m that take technicians out in the morning and back in the evening. In high waves the step from the boat to the turbine is not safe, so the work waits, and a turbine that waits for a repair produces nothing.

Planners use a wave limit from the research literature, about 1.5 m of significant wave height for CTVs ([Petersen et al. 2026](https://arxiv.org/abs/2602.08787)). Limits like this decide how many workable days a farm gets, and with that the number of boats and technicians it needs. This project checks the limit against what the boats actually did, using data anyone can download.

## What we did

1. **Ship positions.** Every AIS position the Danish Maritime Authority received in 2025, one file per day (about 240 GB), filtered to the Horns Rev I–III farms in the North Sea: 13.9 million positions of 742 vessels.
2. **Visits.** A vessel inside a farm (its boundary plus 500 m) for at least 15 minutes. The vessel class comes from its length: CTV 15–40 m, SOV (service operation vessel) 45–120 m.
3. **Waves.** The significant wave height at each farm, every hour, from the Météo-France wave model via Open-Meteo, averaged over the working day (05:00–17:00 UTC, taken from when the boats actually sail).
4. **Compare.** For each of the 365 days: the share of the area's CTVs that went out, against the waves. An S-shaped curve with a ceiling (the share out on calm days) gives the limit: the wave height where the share out falls to half of its calm-weather level.
5. **Check.** Workable days for all 18 Danish offshore farms from the waves of 2022–2025, and a test of how well the limit predicts the next day on months it has not seen.

## What the website shows

**What we studied, why and how**, in plain words, before any chart: the question, why it matters, where and when, the four steps and the main findings.

![What we studied, why and how](docs/screenshots/study.png)

**The wave limit.** Every dot is one day: the share of the CTVs out against the mean wave height. The curve is fitted to all 365 days. The background is green where boats go out and red where they stay in port; dashed lines mark the limit from the data and from the literature. Below it, the limit per season.

![The wave limit: share of crew boats out against wave height](docs/screenshots/limit.png)

**Day by day.** The number of crew boats out each day of 2025, and the wave height of the same days, coloured from calm (green) to rough (red). Storms show up as gaps in the boats.

![Crew boats out and wave height, day by day](docs/screenshots/days.png)

**Workable days per farm.** For every Danish offshore farm and calendar month, the share of days with waves below the limit (2022–2025), with a switch between the limit from the data and the 1.5 m from the literature.

![Workable days per farm and month](docs/screenshots/workable.png)

**Tomorrow?** The next-day test against simple baselines, **Why about 1.5 m?** on what makes the transfer unsafe, and **Data and privacy** with every source, the privacy rules, the limitations and a glossary.

The page works on a phone and has a dark mode.

<p>
  <img src="docs/screenshots/phone.png" alt="The website on a phone" width="260">
  &nbsp;
  <img src="docs/screenshots/dark.png" alt="The wave limit in dark mode" width="560">
</p>

## How it works

```mermaid
flowchart LR
    A[DMA AIS<br/>daily files] -->|filter, local only| B[Positions<br/>Parquet]
    B --> C[Visits per vessel<br/>local only]
    C -->|area, class, ≥ 3 vessels| D[data/aggregates<br/>daily counts]
    E[Open-Meteo<br/>waves and wind] --> F[data/weather<br/>per farm]
    G[ENS register<br/>+ EMODnet] --> H[data/farms<br/>18 farms]
    D --> I[Wave limit<br/>workable days]
    F --> I
    H --> F
    I --> J[Next-day test]
    I --> K[Website<br/>GitHub Pages]
    J --> K
```

Each step is one command (see [Run locally](#run-locally)). Raw positions and single visits stay on the computer that processes them; only counts per area, vessel class and day reach the repository and the website.

| Step | Command | Output |
|---|---|---|
| Wind farm dictionary | `python -m dkoffshore.farms` | [`data/farms.csv`](data/farms.csv), [`data/farms.geojson`](data/farms.geojson) |
| Waves and wind per farm, 2022–2025 | `python -m dkoffshore.weather` | [`data/weather/<farm_id>/`](data/weather) |
| Ship positions near Horns Rev | `python -m dkoffshore.ais` | `data/raw/ais/` (local only) |
| Visits and daily counts | `python -m dkoffshore.visits` | [`data/aggregates/visits_daily.csv`](data/aggregates/visits_daily.csv) |
| Wave limit and workable days | `python -m dkoffshore.windows` | [`reports/weather_windows.json`](reports/weather_windows.json), [`data/aggregates/`](data/aggregates), [`reports/figures/`](reports/figures) |
| Next-day test | `python -m dkoffshore.forecast` | [`reports/forecast.json`](reports/forecast.json) |
| Website data | `python -m dkoffshore.site` | `site/data/offshore.json` |

[`site/index.html`](site/index.html) is one static HTML file with plain JavaScript and SVG charts, in the same style as Danish Power Watch. The workflow [`pages.yml`](.github/workflows/pages.yml) publishes the `site/` folder; [`tests.yml`](.github/workflows/tests.yml) runs the offline tests on every push.

## Results

### The wave limit

2025, 365 days, 2,465 vessel-days, 4–9 CTVs a month at Horns Rev.

- On calm days about **73 %** of the CTV fleet went out. The share falls to half of that at a daytime mean wave height of **1.46 m** (95 % interval 1.41–1.50 m, bootstrap over days). With the daytime maximum instead of the mean the limit is 1.64 m.
- Above a mean wave height of 1.75 m almost no CTV went out: 5 of 557 possible vessel-days.
- Per season:

  | Season | Days | Out on calm days | Wave limit | 95 % interval |
  |---|---:|---:|---:|---:|
  | Winter (Dec–Feb) | 90 | 52 % | 1.66 m | 1.50–1.73 m |
  | Spring (Mar–May) | 92 | 69 % | 1.47 m | 1.38–1.54 m |
  | Summer (Jun–Aug) | 92 | 83 % | 1.40 m | 1.31–1.47 m |
  | Autumn (Sep–Nov) | 91 | 82 % | 1.44 m | 1.34–1.51 m |

Why the curve has a ceiling: there is not always work for the whole fleet, and in winter only about half of the CTVs go out even on calm days. A plain S-curve that must reach 100 % would read that lack of work as a lower wave limit (0.89 m in winter). With the ceiling, the limit is the wave height where the share out halves compared with calm days of the same period.

![Share of CTVs out against wave height](reports/figures/ctv_share_vs_wave_height.png)

### Workable days per farm

The share of days per calendar month with a daytime mean wave height below the limit, from the waves of 2022–2025 ([`workable_days_monthly.csv`](data/aggregates/workable_days_monthly.csv), also for the 1.5 m limit). The North Sea farms (Horns Rev, Thor, Vesterhav) are workable on a quarter to a third of the days in January and on about three quarters from April to August. Farms in the inner Danish waters are almost always workable for a CTV. Rønland and Nissum Bredning are left out: the wave model does not resolve their shallow fjord.

![Workable days per farm and month](reports/figures/workable_days_by_month.png)

### Next day: how many CTVs will go out?

All methods learn from January–August 2025 and are tested on September–December 2025, which they have not seen (a split by time, never at random).

| Method | Mean error, vessels per day | "Most of the fleet goes out": right on |
|---|---:|---:|
| Same as yesterday | 1.58 | 66 % |
| Wave limit: the calm-weather share goes out below 1.45 m, nobody above | 0.62 | 91 % |
| Wave curve (the curve above, fitted on January–August) | **0.61** | **92 %** |
| Model with more inputs: waves, wind, hours of daylight, weekend, yesterday | 0.92 | 78 % |

The simple wave curve beats "same as yesterday" by more than half and is not beaten by the model with more inputs, which predicts too few vessels in the test months (1.5 a day on average, against 1.9 that went out). The weather of each test day is the modelled weather of that day, not a forecast made the evening before, so these errors are a best case.

## Scope and privacy

- **Public data and public knowledge only.** Every threshold or assumption has a public source or is computed from the data.
- **Vessels are analysed by wind farm area and vessel class only** (CTV, SOV, from the vessel's length). The project does not compare service companies, ship owners or operators. Turbine makers appear in the farm dictionary as public metadata with a source, but are not a dimension of the analysis.
- **Only aggregated data is published.** No MMSI numbers, vessel names or single tracks, in the repository or on the website. Names, call signs, IMO numbers and destinations are dropped already while filtering the raw files. The MMSI is kept only in the local, git-ignored files, to follow one vessel through a visit.
- **Counts per area, at least 3 vessels.** At Horns Rev each CTV works at one farm, so a count per farm would describe one to three vessels. A vessel class is published for a month only if at least 3 different vessels of that class visited the area. In 2025 that holds for CTVs in every month (4–9 vessels) but for SOVs only in April, so SOVs are not analysed. The class "other" and totals over all classes are never published, because a total minus the CTV count would reveal the rest.
- **Tested.** A test fails if any committed data, report or website file has a column or key that identifies a vessel, or a published row with fewer than 3 vessels ([`dkoffshore/privacy.py`](dkoffshore/privacy.py)).

## Method details

**Wind farms.** Every offshore turbine in service in the Danish Energy Agency's register (735 turbines, 3,695 MW in October 2026) is matched to the nearest EMODnet farm boundary within 500 m. That gives 18 farms with their number of turbines, capacity, grid connection dates and boundary. Where the register and EMODnet disagree on capacity, the register is used.

**Weather.** Hourly waves (Météo-France MFWAM, about 8 km grid) and wind (ECMWF IFS, 9 km) at the centre of each farm for the fixed period 2022–2025, one model per variable for the whole period. All requests use the nearest *sea* grid cell: the default land cell lies up to 19 km inland for coastal farms and gives about 2 m/s less wind. [`grid_cells.csv`](data/weather/grid_cells.csv) records the cell used for each farm.

**Visits and vessel classes.** Positions of one vessel in one farm zone with no gap over 60 minutes, lasting at least 15 minutes. The length ranges come from public sources: typical CTVs are 18 to just over 30 m ([BMT](https://www.bmt.org/industries/specialised-ship-design/offshore-energy/); [4C Offshore 2019](https://infrastructure.planninginspectorate.gov.uk/wp-content/ipc/uploads/projects/TR010023/TR010023-000932-Associated%20British%20Ports%20-%20Annex%205%20-%20Assessment%20of%20Trends%20in%20the%20European%20CTV%20Market,%204C%20Offshore%20Limited%20(5%20April%202019).pdf)), SOVs about 80 m and small walk-to-work designs 47–60 m ([Spinergie in Offshore Magazine](https://www.offshore-mag.com/what-is/article/55358483/spinergie-what-is-an-sov); [Damen SOV 6017](https://damen.com/vessels/offshore/service-operation-vessels/sov-6017-walk-to-work-vessel); [Ulstein SX250](https://ulstein.com/vessels/csov-sov-vessel/sx250)). Vessels whose AIS ship type rules out wind farm service (fishing, sailing, pleasure, rescue, military) are "other". In 2025 the CTVs at Horns Rev were 18–33 m long.

**Working hours and share out.** The working day runs from the 10th percentile of the hour a CTV trip starts to the 90th percentile of the hour it ends: 05:00–17:00 UTC. The share out on a day is the number of CTVs with a visit divided by the CTVs seen in the area that month.

**The curve.** share out = ceiling × logistic(b0 + b1 × wave height), fitted by maximum likelihood with one observation per vessel and day. The limit is −b0 / b1. A bootstrap over days (1000 draws, 200 per season) gives the 95 % intervals.

**Next-day model.** A logistic regression on standardised features: the daytime mean and maximum wave height, the mean wind, the hours of daylight, the weekend and yesterday's share out.

## Limitations

- **One area and one year.** Horns Rev I–III in 2025. Demand also changes the number of vessels out (planned campaigns, breakdowns, crew rotations); the ceiling of the curve takes only the seasonal part of that into account.
- **Modelled weather.** The weather of the day comes from a wave model with a grid of about 8 km, not from a measurement at the transfer spot, and not from the forecast the crews decided on.
- **CTVs only.** SOVs work in much higher waves, but fewer than 3 were seen at Horns Rev in most months.
- **Fjord farms.** Rønland and Nissum Bredning lie in a shallow fjord that the wave model does not resolve; their wave data is not reliable.
- **AIS timestamps** have no time zone in DMA's files and are treated as UTC. DMA keeps the historical files online "for a limited period of time", so a full re-run may not be possible forever.
- MFWAM runs in 3-hour steps that Open-Meteo interpolates to hours. One day of mean wave period is missing (31 October 2023).

## Data

| Source | What | Licence / terms |
|---|---|---|
| Danish Maritime Authority, [historical AIS data](https://www.dma.dk/safety-at-sea/navigational-information/ais-data) (daily files from [aisdata.ais.dk](http://aisdata.ais.dk/)) | Vessel positions (processed locally, only aggregates published) | Free reuse under the Danish act on the reuse of public sector information; see [DMA's AIS data policy](https://www.dma.dk/safety-at-sea/navigational-information/ais-data/ais-data-management-policy) |
| [Open-Meteo](https://open-meteo.com/), Marine API (MeteoFrance MFWAM) and Historical Weather API (ECMWF IFS) | Hourly waves and wind per farm | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); the free API is for non-commercial use |
| Danish Energy Agency (Energistyrelsen), [Stamdataregister for vindkraftanlæg](https://ens.dk/analyser-og-statistik/data-oversigt-over-energisektoren), file "Vinddata" | Every turbine: capacity, grid connection date, maker, position | Published openly; the source page names no licence and says users are responsible for their use of the data |
| [EMODnet Human Activities](https://emodnet.ec.europa.eu/en/human-activities), WFS layer `emodnet:windfarmspoly` | Wind farm names and boundaries | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Petersen et al. 2026](https://arxiv.org/abs/2602.08787) | Wave limit for CTVs from the literature (1.5 m) | Research paper |

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

Wind farm boundaries: this data was downloaded from the EMODnet Portal (https://emodnet.ec.europa.eu/en/). The data originator is CETMAR.

Weather data by [Open-Meteo.com](https://open-meteo.com/). Waves: MeteoFrance MFWAM, generated using E.U. Copernicus Marine Service Information ([doi:10.48670/moi-00017](https://doi.org/10.48670/moi-00017)). Wind: ECMWF IFS ([ECMWF](https://www.ecmwf.int/), CC BY 4.0).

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
python -m dkoffshore.windows --area horns-rev  # wave limit, workable days, reports/
python -m dkoffshore.forecast --test-from 2025-09-01   # next-day test, reports/forecast.json
python -m dkoffshore.site                      # site/data/offshore.json for the website
python -m http.server 8000 --directory site    # open http://localhost:8000
```

macOS / Linux: `source .venv/bin/activate` instead of the second line. Python 3.14.

The website and the analysis work from the committed aggregates alone: `python -m dkoffshore.site` and the tests do not need the AIS download.

## Project structure

```
dkoffshore/       download and process the data
  ais.py          AIS positions near a farm area, DMA daily files -> Parquet (local only)
  api.py          HTTP client with retries on HTTP 429 and server errors
  farms.py        wind farm dictionary
  forecast.py     next-day model against simple baselines
  privacy.py      check that committed data has no vessel identifiers
  site.py         data file of the website
  store.py        monthly CSV files of hourly data
  visits.py       vessel visits, vessel class and the published daily counts
  weather.py      waves and wind per farm
  windows.py      wave limit and workable days
data/             farm dictionary, weather and aggregated data, committed
data/raw/         raw downloads, local only (git ignores it)
docs/screenshots/ screenshots for this README
reports/          results (JSON) and figures
site/             the website (GitHub Pages)
tests/            offline tests
.github/workflows tests and website
```

Roadmap and open ideas (more areas, 2024, an archive of real forecasts): [ROADMAP.md](ROADMAP.md).

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) ([this project in my portfolio](https://tomasz-grzeskowiak.github.io/#/project/dk-offshore-watch)) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
