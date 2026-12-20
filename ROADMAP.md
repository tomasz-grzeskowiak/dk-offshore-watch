# Roadmap

Small steps, each ending with something that works. Data rules for every step:
a fixed analysis period so the findings do not move, splits by time and never at random,
a simple baseline before any model, and honest limitations.

## B1 · Skeleton and wind farm dictionary

- [x] Repository skeleton: package, offline tests, `requirements.txt`, README, roadmap, CI.
- [x] Farm dictionary from the Stamdataregister (Excel; X/Y to WGS84 with `pyproj`)
      and EMODnet boundaries (WFS `emodnet:windfarmspoly`).
- [x] `data/farms.csv`: name, capacity, year, centre, bounding box. `data/farms.geojson`: boundaries.
- [x] Turbine maker only as metadata, with a source URL. Owner left out: no source used here has it.

## B2 · Weather per farm

- [x] Open-Meteo Marine API and Historical Weather API: wave height and wind, hourly, 2022–2025, for each farm.
      Models pinned (MFWAM, ECMWF IFS), sea grid cells.
- [x] Monthly files, offline tests.

## B3 · AIS MVP

- [x] One farm area (Horns Rev I–III), DMA AIS data: September 2025 first, then all of 2025.
- [x] Filter the large CSV files to the area's bounding box with DuckDB, save to Parquet (local only).
      Names, call signs, IMO numbers and destinations dropped already here.

## B4 · Visits

- [x] `visits` table: a vessel enters the farm area, time spent there (local only).
- [x] Vessel class from length: `CTV`, `SOV`, `other`, ranges from public sources.
- [x] Commit aggregates only, no MMSI. Small cells: counts per area (not per farm), a class only
      with at least 3 vessels in the month, "other" and totals never published.
- [x] The whole year 2025 (365 daily files).
- [x] 2024 at Horns Rev (daily files from March 2024, about 205 GB), to test the 1.46 m limit on a year it has not seen: confirmed, 1.51 m.

## B5 · Weather windows

- [x] At what wave height do vessels stop going out? Computed from the data (logistic fit, bootstrap interval).
- [x] Compare with thresholds from public sources (1.5 m for CTVs, Petersen et al. 2026).
- [x] Workable days per farm and calendar month, 2022–2025.

## B6 · Website

- [x] GitHub Pages, aggregated data only (`site/`, workflow `pages.yml`).
- [x] Link to Danish Power Watch.
- [x] Link back from Danish Power Watch.

## B7 · Optional: forecast

- [x] "Will vessels go out tomorrow?" against simple baselines, trained on January–August 2025, tested on September–December.
- [ ] Use archived weather forecasts instead of the modelled weather of the day.
