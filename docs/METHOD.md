# Method and results in detail

The long version of the [README](../README.md): how each step works, all results, the privacy rules and the limitations.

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
    I --> J[Tests<br/>2024 and next day]
    I --> K[Website<br/>GitHub Pages]
    J --> K
```

Each step is one command (see [Run locally](../README.md#run-locally)). Raw positions and single visits stay on the computer that processes them; only counts per area, vessel class and day reach the repository and the website.

| Step | Command | Output |
|---|---|---|
| Wind farm dictionary | `python -m dkoffshore.farms` | [`data/farms.csv`](../data/farms.csv), [`data/farms.geojson`](../data/farms.geojson) |
| Waves and wind per farm, 2022–2025 | `python -m dkoffshore.weather` | [`data/weather/<farm_id>/`](../data/weather) |
| Ship positions near Horns Rev | `python -m dkoffshore.ais` | `data/raw/ais/` (local only) |
| Visits and daily counts | `python -m dkoffshore.visits` | [`data/aggregates/visits_daily.csv`](../data/aggregates/visits_daily.csv) |
| Wave limit and workable days | `python -m dkoffshore.windows` | [`reports/weather_windows.json`](../reports/weather_windows.json), [`data/aggregates/`](../data/aggregates), [`reports/figures/`](../reports/figures) |
| Next-day test | `python -m dkoffshore.forecast` | [`reports/forecast.json`](../reports/forecast.json) |
| The 2025 limit on 2024 | `python -m dkoffshore.visits --year 2024`, `python -m dkoffshore.validate` | [`data/aggregates/visits_daily_2024.csv`](../data/aggregates/visits_daily_2024.csv), [`reports/validation_2024.json`](../reports/validation_2024.json) |
| Website data | `python -m dkoffshore.site` | `site/data/offshore.json` |

[`site/index.html`](../site/index.html) is one static HTML file with plain JavaScript and SVG charts, in the same style as Danish Power Watch. The workflow [`pages.yml`](../.github/workflows/pages.yml) publishes the `site/` folder; [`tests.yml`](../.github/workflows/tests.yml) runs the offline tests on every push.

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

Why the curve has a ceiling: there is not always work for the whole fleet, and in winter only about half of the CTVs go out even on calm days. A plain S-curve that must reach 100 % would read that lack of work as a lower wave limit: 1.16 m for the whole year and 0.99 m in winter. With the ceiling, the limit is the wave height where the share out halves compared with calm days of the same period.

![Share of CTVs out against wave height](../reports/figures/ctv_share_vs_wave_height.png)

### Does the limit hold in another year?

The curve of 2025 was tested on 1 March to 31 December 2024: 306 days, 2,478 vessel-days, 5–11 CTVs a month, 21.2 million positions. The daily files start in March 2024, so January and February are missing. The plan and the rule below were [committed](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/commit/320719d) before the data was analysed; all settings are those of 2025.

| Period | Days | Out on calm days | Wave limit | 95 % interval |
|---|---:|---:|---:|---:|
| March–December 2024 | 306 | 72 % | 1.51 m | 1.46–1.57 m |
| March–December 2025 | 306 | 76 % | 1.45 m | 1.40–1.50 m |

- **The limit is confirmed** by the rule set in advance: the 95 % interval of the difference (+0.06 m, −0.01 to +0.14 m) contains zero, and the 2024 limit is within 0.25 m of the published 1.46 m. The interval only just contains zero, so a small real difference between the years cannot be ruled out. The 0.25 m is our own choice: one wave-height bin of the analysis.
- **The unchanged 2025 curve predicts the days:** off by 0.94 vessels a day, against 1.64 for "same as yesterday", and right on 91 % of the days about whether most of the fleet goes out (70 % for "same as yesterday"). It predicts 3.8 vessels a day on average; 3.9 went out. As in the next-day test, the weather is the modelled weather of the day.
- **Few boats go out in high waves:** above a mean wave height of 1.75 m, 21 of 586 possible vessel-days (4 %).
- Of the 23 CTVs of 2024, 7 also worked at Horns Rev in 2025, and weather and work carry over from one day to the next. The two years are therefore not fully independent, and the intervals, which treat days as independent, are somewhat too narrow.

### Workable days per farm

The share of days per calendar month with a daytime mean wave height below the limit, from the waves of 2022–2025 ([`workable_days_monthly.csv`](../data/aggregates/workable_days_monthly.csv), also for the 1.5 m limit). The North Sea farms (Horns Rev, Thor, Vesterhav) are workable on a quarter to a third of the days in January and on about three quarters from April to August. Farms in the inner Danish waters are almost always workable for a CTV. Rønland and Nissum Bredning are left out: the wave model does not resolve their shallow fjord.

![Workable days per farm and month](../reports/figures/workable_days_by_month.png)

### Next day: how many CTVs will go out?

All methods learn from January–August 2025 and are tested on September–December 2025, which they have not seen (a split by time, never at random).

| Method | Mean error, vessels per day | "Most of the fleet goes out": right on |
|---|---:|---:|
| Same as yesterday | 1.58 | 66 % |
| Wave limit: the calm-weather share goes out below 1.45 m, nobody above | 0.62 | 91 % |
| Wave curve (the curve above, fitted on January–August) | **0.61** | **92 %** |
| Model with more inputs: waves, wind, hours of daylight, weekend, yesterday | 0.92 | 78 % |

The simple wave curve beats "same as yesterday" by more than half and is not beaten by the model with more inputs, which predicts too few vessels in the test months (1.5 a day on average, against 1.9 that went out). The weather of each test day is the modelled weather of that day, not a forecast made the evening before, so these errors are a best case.

## Method details

**Wind farms.** Every offshore turbine in service in the Danish Energy Agency's register (735 turbines, 3,695 MW in October 2026) is matched to the nearest EMODnet farm boundary within 500 m. That gives 18 farms with their number of turbines, capacity, grid connection dates and boundary. Where the register and EMODnet disagree on capacity, the register is used.

**Weather.** Hourly waves (Météo-France MFWAM, about 8 km grid) and wind (ECMWF IFS, 9 km) at the centre of each farm for the fixed period 2022–2025, one model per variable for the whole period. All requests use the nearest *sea* grid cell: the default land cell lies up to 19 km inland for coastal farms and gives about 2 m/s less wind. [`grid_cells.csv`](../data/weather/grid_cells.csv) records the cell used for each farm.

**Visits and vessel classes.** Positions of one vessel in one farm zone with no gap over 60 minutes, lasting at least 15 minutes. The length ranges come from public sources: typical CTVs are 18 to just over 30 m ([BMT](https://www.bmt.org/industries/specialised-ship-design/offshore-energy/); [4C Offshore 2019](https://infrastructure.planninginspectorate.gov.uk/wp-content/ipc/uploads/projects/TR010023/TR010023-000932-Associated%20British%20Ports%20-%20Annex%205%20-%20Assessment%20of%20Trends%20in%20the%20European%20CTV%20Market,%204C%20Offshore%20Limited%20(5%20April%202019).pdf)), SOVs about 80 m and small walk-to-work designs 47–60 m ([Spinergie in Offshore Magazine](https://www.offshore-mag.com/what-is/article/55358483/spinergie-what-is-an-sov); [Damen SOV 6017](https://damen.com/vessels/offshore/service-operation-vessels/sov-6017-walk-to-work-vessel); [Ulstein SX250](https://ulstein.com/vessels/csov-sov-vessel/sx250)). Vessels whose AIS ship type rules out wind farm service (fishing, sailing, pleasure, rescue, military) are "other". In 2025 the CTVs at Horns Rev were 18–33 m long.

**Working hours and share out.** The working day runs from the 10th percentile of the hour a CTV trip starts to the 90th percentile of the hour it ends: 05:00–17:00 UTC. The share out on a day is the number of CTVs with a visit divided by the CTVs seen in the area that month.

**The curve.** share out = ceiling × logistic(b0 + b1 × wave height), fitted by maximum likelihood with one observation per vessel and day. The limit is −b0 / b1. A bootstrap over days (1000 draws, 200 per season) gives the 95 % intervals.

**Next-day model.** A logistic regression on standardised features: the daytime mean and maximum wave height, the mean wind, the hours of daylight, the weekend and yesterday's share out.

## Scope and privacy

- **Public data and public knowledge only.** Every threshold or assumption has a public source or is computed from the data.
- **Vessels are analysed by wind farm area and vessel class only** (CTV, SOV, from the vessel's length). The project does not compare service companies, ship owners or operators. Turbine makers appear in the farm dictionary as public metadata with a source, but are not a dimension of the analysis.
- **Only aggregated data is published.** No MMSI numbers, vessel names or single tracks, in the repository or on the website. Names, call signs, IMO numbers and destinations are dropped already while filtering the raw files. The MMSI is kept only in the local, git-ignored files, to follow one vessel through a visit.
- **Counts per area, at least 3 vessels.** At Horns Rev each CTV works at one farm, so a count per farm would describe one to three vessels. A vessel class is published for a month only if at least 3 different vessels of that class visited the area. In 2025 that holds for CTVs in every month (4–9 vessels) but for SOVs only in April (in 2024 from September to November), so SOVs are not analysed. The class "other" and totals over all classes are never published, because a total minus the CTV count would reveal the rest.
- **Tested.** A test fails if any committed data, report or website file has a column or key that identifies a vessel, or a published row with fewer than 3 vessels ([`dkoffshore/privacy.py`](../dkoffshore/privacy.py)).

## Limitations

- **One area, one year and a check on another.** Horns Rev I–III in 2025, tested on March–December 2024. For January and February there is only 2025. Demand also changes the number of vessels out (planned campaigns, breakdowns, crew rotations); the ceiling of the curve takes only the seasonal part of that into account.
- **Not exactly the same limit.** The 1.5 m in the literature is a limit for the transfer itself. The 1.46 m here is the mean over the working day at which half as many boats go out as on calm days. They are close, but they are not the same quantity.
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

## Project structure

```
dkoffshore/       download and process the data
  ais.py          AIS positions near a farm area, DMA daily files -> Parquet (local only)
  api.py          HTTP client with retries on HTTP 429 and server errors
  farms.py        wind farm dictionary
  forecast.py     next-day model against simple baselines
  privacy.py      check that committed data has no vessel identifiers
  site.py         data file of the website
  validate.py     the 2025 wave limit tested on 2024
  store.py        monthly CSV files of hourly data
  visits.py       vessel visits, vessel class and the published daily counts
  weather.py      waves and wind per farm
  windows.py      wave limit and workable days
data/             farm dictionary, weather and aggregated data, committed
data/raw/         raw downloads, local only (git ignores it)
docs/             this page and the screenshots of the README
reports/          results (JSON) and figures
site/             the website (GitHub Pages)
tests/            offline tests
.github/workflows tests and website
```
