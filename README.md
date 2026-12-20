# DK Offshore Watch

**At what wave height do the crew boats of Danish offshore wind farms stay in port?** And on how many days a month is that height not exceeded at each farm? This project measures it from public data only: a year of ship positions (AIS) from the Danish Maritime Authority, hourly wave data and the Danish wind farm register.

**Website: [tomasz-grzeskowiak.github.io/dk-offshore-watch](https://tomasz-grzeskowiak.github.io/dk-offshore-watch/)**

[![Tests](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/tests.yml)
[![Website](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/pages.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/actions/workflows/pages.yml)

Sister project: [Danish Power Watch](https://github.com/tomasz-grzeskowiak/dk-power-watch) ([website](https://tomasz-grzeskowiak.github.io/dk-power-watch/)), which forecasts when Danish electricity is cleanest and cheapest.

![The answer at the top of the website: crew boats stay in port above 1.46 m waves](docs/screenshots/dashboard.png)

## In short

- At Horns Rev in 2025 the share of crew transfer vessels (CTVs) that went out **halved at a mean wave height of 1.46 m** over the working day (95 % interval 1.41–1.50 m), close to the 1.5 m limit in the research literature.
- **The limit holds in another year.** In March–December 2024, which the curve had never seen, the share halved at 1.51 m (1.46–1.57 m). The test and its pass rule were written down before the 2024 data was looked at.
- The limit hardly changes with the season (1.40–1.66 m). The amount of work does: on calm days 52 % of the boats went out in winter and 83 % in summer.
- The North Sea farms are workable on about a third of the days in winter and on three quarters from April to August, the farms in the inner Danish waters almost every day.
- On four months it had not seen, a simple curve of the wave height was off by **0.6 boats a day**, against 1.6 for "same as yesterday".

## Why

Technicians reach most turbines on crew transfer vessels, boats of 15–40 m. In high waves the step from the boat to the turbine is not safe, so the work waits, and a turbine that waits for a repair produces nothing. Planners use a limit from the literature, about 1.5 m for CTVs ([Petersen et al. 2026](https://arxiv.org/abs/2602.08787)). This project compares it with what the boats actually did.

## How

1. **Ship positions.** All Danish AIS data of 2025 (about 240 GB), filtered with DuckDB to the Horns Rev I–III farms in the North Sea: 13.9 million positions.
2. **Visits.** A vessel inside a farm for at least 15 minutes. Its length gives the class: CTV 15–40 m.
3. **Waves.** Hourly wave height at each farm from the Météo-France wave model, averaged over the working day.
4. **Compare.** For each of the 365 days, the share of the CTVs that went out against the waves. An S-shaped curve gives the limit: where the share falls to half of its calm-weather level.
5. **Check.** The same curve against 306 days of 2024, a next-day test on months the methods have not seen, and workable days per farm from the waves of 2022–2025.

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

All results, the method and the output of each step: **[docs/METHOD.md](docs/METHOD.md)**.

## What the website shows

**The wave limit.** Every dot is one day. Green is where the boats go out, red where they stay in port.

![The wave limit: share of crew boats out against wave height](docs/screenshots/limit.png)

**Another year.** The black curve was fitted on 2025. The full dots are 2024, the rings 2025.

![The 2025 curve against the days of 2024](docs/screenshots/validation.png)

**Workable days per farm**, for 16 of the 18 Danish offshore farms and each calendar month. The other two lie in a fjord that the wave model does not resolve.

![Workable days per farm and month](docs/screenshots/workable.png)

The page also shows the boats and waves day by day and the next-day test. It works on a phone and has a dark mode.

<p>
  <img src="docs/screenshots/phone.png" alt="The website on a phone" width="260">
  &nbsp;
  <img src="docs/screenshots/dark.png" alt="The wave limit in dark mode" width="560">
</p>

## Key decisions

- **A curve with a ceiling.** Even on calm days not every boat has work, least of all in winter. A standard S-curve, which must reach 100 %, mistakes that for a lower wave limit: 1.16 m for the year and 0.99 m in winter. Letting the curve level off at the calm-weather share gives 1.46 m, and similar limits in all four seasons.
- **The test was planned before the data.** The rule for "confirmed", "contradicted" or "inconclusive" was [committed](https://github.com/tomasz-grzeskowiak/dk-offshore-watch/commit/320719d) before the 2024 files were analysed, so it could not be bent to fit the answer.
- **The simple method won.** A model with wind, daylight, weekend and yesterday's boats as extra inputs was worse on the unseen months than the wave curve alone (0.9 against 0.6 boats a day). Both results are published.
- **Split by time, not at random.** The methods learn from January–August and are tested on September–December, as a real forecast would be.
- **Privacy before detail.** Only counts per area are published, and only for months with at least 3 vessels of a class. No vessel names, MMSI numbers, tracks or company comparisons. That cost the analysis of the larger service vessels, as too few were there. A test checks the published files.

## Limitations

- One area, one year and a check on ten months of another. The daily files start in March 2024, so the limit for January and February rests on 2025 alone. Of the 23 boats of 2024, 7 also worked there in 2025, so the two years are not fully independent.
- The 2024 limit is 0.06 m higher than in the same months of 2025 (95 % interval −0.01 to +0.14 m). A small real difference between the years cannot be ruled out.
- The weather is modelled, not measured at the turbine, and it is the weather of the day, not the forecast the crews had. The next-day errors are therefore a best case.
- The 1.5 m in the literature is a limit for the transfer itself; the 1.46 m is a mean over the working day. They are close, but not the same quantity.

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
python -m dkoffshore.ais --area horns-rev --start 2024-03-01 --end 2025-01-01   # the test year, about 205 GB
python -m dkoffshore.visits --area horns-rev --year 2024   # data/aggregates/visits_daily_2024.csv
python -m dkoffshore.validate                  # the 2025 limit on 2024, reports/validation_2024.json
python -m dkoffshore.site                      # site/data/offshore.json for the website
python -m http.server 8000 --directory site    # open http://localhost:8000
```

macOS / Linux: `source .venv/bin/activate` instead of the second line. Python 3.14.

The `windows`, `forecast`, `validate` and `site` steps and the tests work from the committed data, without the AIS download.

## Data

Public data only: [Danish Maritime Authority](https://www.dma.dk/safety-at-sea/navigational-information/ais-data) (ship positions), [Open-Meteo](https://open-meteo.com/) (waves and wind), [Danish Energy Agency](https://ens.dk/analyser-og-statistik/data-oversigt-over-energisektoren) (turbine register) and [EMODnet](https://emodnet.ec.europa.eu/en/human-activities) (farm boundaries). Licences and terms are in [docs/METHOD.md](docs/METHOD.md#data).

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

Wind farm boundaries: this data was downloaded from the EMODnet Portal (https://emodnet.ec.europa.eu/en/). The data originator is CETMAR.

Weather data by [Open-Meteo.com](https://open-meteo.com/). Waves: MeteoFrance MFWAM, generated using E.U. Copernicus Marine Service Information ([doi:10.48670/moi-00017](https://doi.org/10.48670/moi-00017)). Wind: ECMWF IFS ([ECMWF](https://www.ecmwf.int/), CC BY 4.0).

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) ([this project in my portfolio](https://tomasz-grzeskowiak.github.io/#/project/dk-offshore-watch)) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)

Built with AI-assisted development (Claude Code): the assistant wrote most of the code and text. I set the scope and the privacy rules, chose between the options and approved what was published.
