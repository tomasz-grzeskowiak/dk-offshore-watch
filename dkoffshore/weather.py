"""Hourly waves and wind for every wind farm, from Open-Meteo.

Two free Open-Meteo APIs (CC BY 4.0, non-commercial use), one point per farm (the
centre in data/farms.csv):

- **Waves**: Marine API, model MeteoFrance MFWAM (0.08°, about 8 km, available from
  October 2021; the model step is 3 hours and Open-Meteo interpolates to hours).
- **Wind**: Historical Weather API, model ECMWF IFS (9 km, available from 2017).

Both models are pinned, so the series does not switch models in the middle of the
period. Both requests use `cell_selection=sea`: by default the Historical Weather API
prefers a land grid cell, which for coastal farms is several kilometres inland and
gives about 2 m/s less wind at 10 m.

Command line:

    python -m dkoffshore.weather                          # all farms, 2022-2025
    python -m dkoffshore.weather --farm horns-rev-i --start 2024-01-01 --end 2024-02-01

Data is requested one calendar year per farm and API. Open-Meteo counts a request
longer than two weeks as several calls: a full download of 18 farms x 4 years is
144 requests and about 3,800 counted calls, under the free limit of 5,000 per hour
and 10,000 per day.

Output: data/weather/<farm_id>/YYYY-MM.csv (UTC hours) and data/weather/grid_cells.csv
(which model grid cell was used for each farm and how far it is from the farm centre).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Iterator

import pandas as pd
from pyproj import Geod

from dkoffshore import api, store

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
WEATHER_DIR = DATA_DIR / "weather"

# Fixed analysis period: complete years with MFWAM wave data (end exclusive).
DEFAULT_START = date(2022, 1, 1)
DEFAULT_END = date(2026, 1, 1)
REQUEST_PAUSE_S = 3.0


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    model: str
    variables: dict[str, str]          # Open-Meteo name -> our column name (with unit)
    extra: dict[str, str] = field(default_factory=dict)


WAVES = Source(
    name="waves",
    url="https://marine-api.open-meteo.com/v1/marine",
    model="meteofrance_wave",
    variables={
        "wave_height": "wave_height_m",            # significant wave height, all waves
        "wave_period": "wave_period_s",            # mean period (MFWAM has no peak period)
        "wave_direction": "wave_direction_deg",    # where the waves come from
        "wind_wave_height": "wind_wave_height_m",
        "swell_wave_height": "swell_wave_height_m",
    },
)

WIND = Source(
    name="wind",
    url="https://archive-api.open-meteo.com/v1/archive",
    model="ecmwf_ifs",
    variables={
        "wind_speed_10m": "wind_speed_10m_ms",
        "wind_speed_100m": "wind_speed_100m_ms",
        "wind_direction_10m": "wind_direction_10m_deg",
        "wind_gusts_10m": "wind_gusts_10m_ms",
    },
    extra={"wind_speed_unit": "ms"},
)

SOURCES = (WAVES, WIND)
COLUMNS = [store.TIME_COL] + [c for s in SOURCES for c in s.variables.values()]
GRID_COLUMNS = ["farm_id", "source", "model", "cell_lat", "cell_lon", "distance_km"]

_geod = Geod(ellps="WGS84")


def year_windows(start: date, end: date) -> Iterator[tuple[date, date]]:
    """Split [start, end) into windows that never cross a year boundary."""
    current = start
    while current < end:
        stop = min(date(current.year + 1, 1, 1), end)
        yield current, stop
        current = stop


def request_params(source: Source, lat: float, lon: float, start: date, end: date) -> dict:
    """Query for [start, end): Open-Meteo's end_date is inclusive."""
    return {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": (end - timedelta(days=1)).isoformat(),
        "hourly": ",".join(source.variables),
        "models": source.model,
        "cell_selection": "sea",
        "timezone": "GMT",
        **source.extra,
    }


def response_to_frame(payload: dict, source: Source) -> pd.DataFrame:
    """Open-Meteo JSON -> DataFrame with a UTC time column and our column names."""
    if payload.get("utc_offset_seconds", 0) != 0:
        raise ValueError(f"{source.name}: expected UTC times, got offset {payload['utc_offset_seconds']}s")
    hourly = payload["hourly"]
    df = pd.DataFrame({store.TIME_COL: pd.to_datetime(hourly["time"], utc=True)})
    for api_name, column in source.variables.items():
        df[column] = pd.to_numeric(pd.Series(hourly[api_name], dtype="object"), errors="coerce")
    return df


def grid_cell(payload: dict, farm: pd.Series, source: Source) -> dict:
    distance_m = _geod.inv(farm["centre_lon"], farm["centre_lat"], payload["longitude"], payload["latitude"])[2]
    return {"farm_id": farm["farm_id"], "source": source.name, "model": source.model,
            "cell_lat": round(payload["latitude"], 4), "cell_lon": round(payload["longitude"], 4),
            "distance_km": round(distance_m / 1000, 1)}


def fetch_farm(farm: pd.Series, start: date, end: date,
               get_json: Callable = api.get_json) -> tuple[pd.DataFrame, list[dict]]:
    """Waves and wind for one farm and one window, joined on the hour."""
    frames, cells = [], []
    for source in SOURCES:
        payload = get_json(source.url, request_params(source, farm["centre_lat"], farm["centre_lon"], start, end))
        frames.append(response_to_frame(payload, source))
        cells.append(grid_cell(payload, farm, source))
    df = frames[0].merge(frames[1], on=store.TIME_COL, how="outer")
    return df[COLUMNS], cells


def save_grid_cells(cells: list[dict], weather_dir: Path) -> None:
    path = weather_dir / "grid_cells.csv"
    new = pd.DataFrame(cells, columns=GRID_COLUMNS)
    if path.exists():
        new = pd.concat([pd.read_csv(path), new], ignore_index=True)
    new = new.drop_duplicates(subset=["farm_id", "source"], keep="last").sort_values(["farm_id", "source"])
    path.parent.mkdir(parents=True, exist_ok=True)
    new.to_csv(path, index=False, lineterminator="\n")


def polite_get_json(url: str, params: dict) -> dict:
    """A one-year request counts as ~26 calls; 3 s between requests keeps us under 600 calls a minute."""
    return api.get_json(url, params, pause=REQUEST_PAUSE_S)


def update(farms: pd.DataFrame, start: date, end: date, *, get_json: Callable = polite_get_json,
           weather_dir: Path = WEATHER_DIR,
           log: Callable[[str], None] = lambda msg: print(msg, flush=True)) -> int:
    """Download and store waves and wind for every farm; return the number of hours stored."""
    total, cells = 0, {}
    for _, farm in farms.iterrows():
        for a, b in year_windows(start, end):
            df, farm_cells = fetch_farm(farm, a, b, get_json)
            store.save(df, weather_dir / farm["farm_id"])
            cells.update({(c["farm_id"], c["source"]): c for c in farm_cells})
            missing = int(df[COLUMNS[1:]].isna().any(axis=1).sum())
            log(f"{farm['farm_id']}: {a}..{b} -> {len(df)} hours"
                + (f", {missing} with gaps" if missing else ""))
            total += len(df)
    save_grid_cells(list(cells.values()), weather_dir)
    return total


def load(farm_id: str, start=None, end=None, weather_dir: Path = WEATHER_DIR) -> pd.DataFrame:
    """Stored hourly weather of one farm, in UTC."""
    return store.load(weather_dir / farm_id, start, end)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download hourly waves and wind for each wind farm.")
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START, help="first day (incl.)")
    parser.add_argument("--end", type=date.fromisoformat, default=DEFAULT_END, help="last day (excl.)")
    parser.add_argument("--farm", action="append", help="farm_id from data/farms.csv (repeatable; default all)")
    args = parser.parse_args(argv)

    farms = pd.read_csv(DATA_DIR / "farms.csv")
    if args.farm:
        unknown = set(args.farm) - set(farms["farm_id"])
        if unknown:
            parser.error(f"unknown farm_id: {', '.join(sorted(unknown))}")
        farms = farms[farms["farm_id"].isin(args.farm)]
    hours = update(farms, args.start, args.end)
    print(f"{len(farms)} farms, {hours} hours -> {WEATHER_DIR.relative_to(ROOT).as_posix()}/")


if __name__ == "__main__":
    main()
