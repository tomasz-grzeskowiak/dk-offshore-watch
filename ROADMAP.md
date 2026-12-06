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

- [x] One farm area (Horns Rev I–III), one month of DMA AIS data: September 2025.
- [x] Filter the large CSV files to the area's bounding box with DuckDB, save to Parquet (local only).
      Names, call signs, IMO numbers and destinations dropped already here.

## B4 · Visits

- [ ] `visits` table: a vessel enters the farm area, time spent there.
- [ ] Vessel class from length: `CTV`, `SOV`, `other`.
- [ ] Commit aggregates only (visits per day, farm and class), no MMSI.
      Check small cells: with one SOV per farm, a daily count can point to a single vessel.

## B5 · Weather windows

- [ ] At what wave height do vessels stop going out? Computed from the data.
- [ ] Compare with thresholds from public sources.

## B6 · Website

- [ ] GitHub Pages, aggregated data only.
- [ ] Links to and from Danish Power Watch.

## B7 · Optional: forecast

- [ ] "Will vessels go out tomorrow?" from the wave forecast, against a simple baseline.
