"""Vessel visits to the wind farms, and the daily aggregates that may be published.

A **visit** is a run of AIS positions of one vessel inside one farm zone (the EMODnet
polygon plus `ZONE_BUFFER_M`) with no gap longer than `VISIT_GAP`, lasting at least
`MIN_VISIT`. Shorter stays are ships passing through.

The **vessel class** comes from the length in AIS, with ranges from public sources:

- CTV (crew transfer vessel), 15-40 m: typical CTVs are 18 to just over 30 m long,
  most of them 24-27 m (BMT; 4C Offshore, "Assessment of Trends in the European CTV
  Market", 2019).
- SOV (service operation vessel), 45-120 m: typically about 80 m; small walk-to-work
  designs are 47-60 m (Spinergie / Offshore Magazine "What is an SOV?"; Damen SOV 6017;
  Ulstein SX250).
- other: everything else, and vessels whose AIS ship type rules out wind farm service
  (fishing, sailing, pleasure, search and rescue, military, ...). "Cargo" only rules out
  the SOV range: some CTVs report the ship type "Cargo".

The visits table has MMSI numbers and stays in data/raw/. Only daily aggregates per
**area** (a group of neighbouring farms) and service class (CTV, SOV) are published, and
only for a class that had at least `MIN_VESSELS` different vessels in the area in that month. Otherwise
a daily count would describe a single vessel. A total over all classes is not published
either: subtracting one published class from it could reveal another.

Command line:

    python -m dkoffshore.visits --area horns-rev               # the analysis year, 2025
    python -m dkoffshore.visits --area horns-rev --year 2024   # the validation year

Output: data/raw/visits/<area>.parquet (local) and data/aggregates/visits_daily.csv. Another
year gets its own files (`<area>-2024.parquet`, `visits_daily_2024.csv`), so that the results
of the analysis year do not move.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from dkoffshore import ais
from dkoffshore.privacy import assert_no_identifiers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
VISITS_DIR = DATA_DIR / "raw" / "visits"
AGGREGATES_CSV = DATA_DIR / "aggregates" / "visits_daily.csv"

ANALYSIS_YEAR = 2025
ZONE_BUFFER_M = 500
VISIT_GAP = pd.Timedelta(minutes=60)
MIN_VISIT = pd.Timedelta(minutes=15)
MIN_VESSELS = 3

CTV_LENGTH_M = (15, 40)
SOV_LENGTH_M = (45, 120)
NOT_SERVICE_TYPES = {
    "Fishing", "Sailing", "Pleasure", "SAR", "Military", "Law enforcement", "Dredging",
    "Towing", "Towing long/wide", "Tug", "Tanker", "Diving", "Anti-pollution", "Medical",
}
NOT_SOV_TYPES = {"Cargo"}
CLASSES = ("CTV", "SOV", "other")
# "other" is a mixed group (rescue boats, yachts, ...) and not part of the question; one vessel
# usually dominates it, so it is never published.
PUBLISHED_CLASSES = ("CTV", "SOV")

AGGREGATE_COLUMNS = ["date", "area", "vessel_class", "vessels", "visits", "vessel_hours", "fleet_size_month"]

_to_utm = Transformer.from_crs("EPSG:4326", "EPSG:25832", always_xy=True)


def vessel_class(length_m: float | None, ship_type: str | None) -> str:
    """CTV, SOV or other, from the AIS length and ship type."""
    if ship_type in NOT_SERVICE_TYPES or length_m is None or pd.isna(length_m):
        return "other"
    if CTV_LENGTH_M[0] <= length_m <= CTV_LENGTH_M[1]:
        return "CTV"
    if SOV_LENGTH_M[0] <= length_m <= SOV_LENGTH_M[1] and ship_type not in NOT_SOV_TYPES:
        return "SOV"
    return "other"


def vessels(positions: pd.DataFrame) -> pd.DataFrame:
    """One row per MMSI: the length (most common value) and ship type (most common real value) and class."""
    def most_common(s: pd.Series):
        s = s.dropna()
        if not pd.api.types.is_numeric_dtype(s):
            s = s[s != "Undefined"]
        return s.mode().iat[0] if len(s) else None

    out = positions.groupby("mmsi").agg(length_m=("length_m", most_common), ship_type=("ship_type", most_common))
    out["vessel_class"] = [vessel_class(l, t) for l, t in zip(out["length_m"], out["ship_type"])]
    return out


def farm_zones(geojson: dict, farm_ids: list[str], buffer_m: float = ZONE_BUFFER_M) -> dict:
    """farm_id -> zone polygon in UTM 32N metres (farm boundary plus buffer)."""
    zones = {}
    for feature in geojson["features"]:
        farm_id = feature["properties"]["farm_id"]
        if farm_id in farm_ids:
            geom = shape(feature["geometry"])
            utm = shapely.transform(geom, lambda xy: np.column_stack(_to_utm.transform(xy[:, 0], xy[:, 1])))
            zones[farm_id] = utm.buffer(buffer_m)
    missing = set(farm_ids) - set(zones)
    if missing:
        raise ValueError(f"no boundary for {sorted(missing)}")
    return zones


def find_visits(positions: pd.DataFrame, zones: dict) -> pd.DataFrame:
    """Visits of each vessel to each farm zone. Contains MMSI: keep it in data/raw/."""
    df = positions.sort_values(["mmsi", "time_utc"]).reset_index(drop=True)
    x, y = _to_utm.transform(df["longitude"].to_numpy(), df["latitude"].to_numpy())
    points = shapely.points(x, y)
    df["farm_id"] = None
    for farm_id, zone in zones.items():
        df.loc[shapely.contains(zone, points), "farm_id"] = farm_id
    inside = df[df["farm_id"].notna()]
    columns = ["mmsi", "farm_id", "start_utc", "end_utc", "hours", "positions"]
    if inside.empty:
        return pd.DataFrame(columns=columns)

    new_visit = ((inside["mmsi"] != inside["mmsi"].shift())
                 | (inside["farm_id"] != inside["farm_id"].shift())
                 | (inside["time_utc"].diff() > VISIT_GAP))
    visits = (inside.assign(visit=new_visit.cumsum())
              .groupby("visit")
              .agg(mmsi=("mmsi", "first"), farm_id=("farm_id", "first"),
                   start_utc=("time_utc", "min"), end_utc=("time_utc", "max"), positions=("time_utc", "size")))
    visits["hours"] = (visits["end_utc"] - visits["start_utc"]).dt.total_seconds() / 3600
    visits = visits[visits["end_utc"] - visits["start_utc"] >= MIN_VISIT]
    return visits[columns].reset_index(drop=True)


def _split_by_day(visits: pd.DataFrame) -> pd.DataFrame:
    """One row per visit and UTC day it touches, with the hours spent in the zone that day."""
    rows = []
    for v in visits.itertuples(index=False):
        day = v.start_utc.normalize()
        while day <= v.end_utc:
            nxt = day + pd.Timedelta(days=1)
            start, end = max(v.start_utc, day), min(v.end_utc, nxt)
            rows.append({"mmsi": v.mmsi, "vessel_class": v.vessel_class, "date": day.date(),
                         "starts": v.start_utc >= day and v.start_utc < nxt,
                         "hours": (end - start).total_seconds() / 3600})
            day = nxt
    return pd.DataFrame(rows, columns=["mmsi", "vessel_class", "date", "starts", "hours"])


def daily_aggregates(visits: pd.DataFrame, area: str, days: list, min_vessels: int = MIN_VESSELS) -> pd.DataFrame:
    """Visits per day and class for an area, for every observed day, publishable classes only.

    `visits` needs a `vessel_class` column. `days` are the days with AIS data, so that days
    without any visit appear with zeros instead of being missing.
    """
    per_day = _split_by_day(visits)
    months = pd.Series(pd.to_datetime(pd.Series(days)).dt.to_period("M").unique())
    rows = []
    for vessel_class_ in PUBLISHED_CLASSES:
        cls = per_day[per_day["vessel_class"] == vessel_class_]
        for month in months:
            in_month = cls[pd.to_datetime(cls["date"]).dt.to_period("M") == month]
            fleet = in_month["mmsi"].nunique()
            if fleet < min_vessels:
                continue  # would describe one or two vessels
            for day in [d for d in days if pd.Period(d, "M") == month]:
                on_day = in_month[in_month["date"] == day]
                rows.append({"date": day, "area": area, "vessel_class": vessel_class_,
                             "vessels": on_day["mmsi"].nunique(), "visits": int(on_day["starts"].sum()),
                             "vessel_hours": round(on_day["hours"].sum(), 1), "fleet_size_month": fleet})
    out = pd.DataFrame(rows, columns=AGGREGATE_COLUMNS)
    return out.sort_values(["date", "vessel_class"], ignore_index=True)


def save_aggregates(agg: pd.DataFrame, area: str, path: Path = AGGREGATES_CSV, min_vessels: int = MIN_VESSELS) -> None:
    """Replace the area's rows in the published CSV, after the privacy checks."""
    assert_no_identifiers(agg.columns, "visits_daily")
    if (agg["fleet_size_month"] < min_vessels).any():
        raise ValueError(f"cells with fewer than {min_vessels} vessels must not be published")
    if path.exists():
        old = pd.read_csv(path)
        agg = pd.concat([old[old["area"] != area], agg.astype({"date": str})], ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    agg.sort_values(["area", "date", "vessel_class"]).to_csv(path, index=False, lineterminator="\n")


def output_paths(area: str, year: int) -> tuple[Path, Path]:
    """(local visits table, published daily counts) of a year."""
    if year == ANALYSIS_YEAR:
        return VISITS_DIR / f"{area}.parquet", AGGREGATES_CSV
    return VISITS_DIR / f"{area}-{year}.parquet", AGGREGATES_CSV.with_name(f"visits_daily_{year}.csv")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Find vessel visits in an area and write the daily aggregates.")
    parser.add_argument("--area", choices=sorted(ais.AREAS), default="horns-rev")
    parser.add_argument("--year", type=int, default=ANALYSIS_YEAR)
    args = parser.parse_args(argv)

    positions = ais.load(args.area, f"{args.year}-01-01", f"{args.year + 1}-01-01")
    if positions.empty:
        parser.error(f"no AIS data for {args.area} in {args.year}; run python -m dkoffshore.ais first")
    days = sorted(pd.to_datetime([p.stem for p in (ais.AIS_DIR / args.area).glob(f"{args.year}-*.parquet")]).date)
    visits_path, csv_path = output_paths(args.area, args.year)
    geojson = json.loads((DATA_DIR / "farms.geojson").read_text(encoding="utf-8"))
    zones = farm_zones(geojson, ais.AREAS[args.area])

    found = find_visits(positions, zones)
    found = found.join(vessels(positions)["vessel_class"], on="mmsi")
    VISITS_DIR.mkdir(parents=True, exist_ok=True)
    found.to_parquet(visits_path, index=False)

    agg = daily_aggregates(found, args.area, days)
    save_aggregates(agg, args.area, csv_path)
    by_class = found.groupby("vessel_class")["mmsi"].nunique().to_dict()
    print(f"{args.area}: {len(days)} days, {len(found)} visits by {found['mmsi'].nunique()} vessels {by_class}; "
          f"published classes: {sorted(agg['vessel_class'].unique())} -> {csv_path.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
