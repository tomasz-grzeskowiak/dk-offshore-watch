"""Ship positions (AIS) near the wind farms, from the Danish Maritime Authority.

The Danish Maritime Authority (DMA) publishes historical AIS data for free as one
zip file per day (about 0.7 GB; the CSV inside is about 4 GB and 29 million rows)
in a public bucket, http://aisdata.ais.dk/. Older years are packed per month.

For each day this module:

1. downloads the zip into data/raw/ais/zips/,
2. unpacks the CSV into a temporary folder,
3. keeps, with one DuckDB SQL query, only ship positions inside the bounding box of
   an area (a group of farms, plus a margin), and only the columns the analysis needs,
4. writes them to data/raw/ais/<area>/<day>.parquet and deletes the CSV (and the zip,
   unless asked to keep it).

Everything stays in data/raw/, which git ignores: these files contain MMSI numbers.
Vessel names, call signs, IMO numbers and destinations are dropped already here,
because the analysis never needs them. Only aggregates leave data/raw/ (step B4).

DMA's conditions: data must not be combined with other data in a way that makes
persons identifiable. This project only publishes counts per farm, vessel class and day.

Command line:

    python -m dkoffshore.ais --area horns-rev --start 2025-09-01 --end 2025-10-01
"""

from __future__ import annotations

import argparse
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

import duckdb
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
AIS_DIR = DATA_DIR / "raw" / "ais"

BUCKET_URL = "http://aisdata.ais.dk.s3.eu-central-1.amazonaws.com"
DAILY_KEY = re.compile(r"(?:^|/)aisdk-(\d{4}-\d{2}-\d{2})\.zip$")

# Groups of farms that are analysed together. Horns Rev I-III lie next to each other.
AREAS = {"horns-rev": ["horns-rev-i", "horns-rev-ii", "horns-rev-iii"]}
MARGIN_DEG = 0.02  # about 2 km north-south, 1.3 km east-west at 55.5° N

# The CSV columns in order (the header says "# Timestamp", "A", "B", ...).
CSV_COLUMNS = [
    "timestamp", "type_of_mobile", "mmsi", "latitude", "longitude", "navigational_status",
    "rot", "sog", "cog", "heading", "imo", "callsign", "name", "ship_type", "cargo_type",
    "width", "length", "position_fixing_device", "draught", "destination", "eta",
    "data_source_type", "size_a", "size_b", "size_c", "size_d",
]

# What we keep. MMSI is needed to follow a vessel through a day (B4), length to tell CTV from SOV.
FILTER_SQL = """
SELECT
    strptime(timestamp, '%d/%m/%Y %H:%M:%S')       AS time_utc,
    TRY_CAST(mmsi AS BIGINT)                         AS mmsi,
    type_of_mobile,
    TRY_CAST(latitude AS DOUBLE)                     AS latitude,
    TRY_CAST(longitude AS DOUBLE)                    AS longitude,
    navigational_status,
    TRY_CAST(sog AS DOUBLE)                          AS sog_kn,
    TRY_CAST(cog AS DOUBLE)                          AS cog_deg,
    TRY_CAST(heading AS DOUBLE)                      AS heading_deg,
    ship_type,
    TRY_CAST(length AS DOUBLE)                       AS length_m,
    TRY_CAST(width AS DOUBLE)                        AS width_m
FROM read_csv(?, header = true, names = ?, all_varchar = true,
              delim = ',', quote = '"', escape = '"',
              ignore_errors = true, store_rejects = true)
WHERE type_of_mobile IN ('Class A', 'Class B')
  AND TRY_CAST(latitude AS DOUBLE)  BETWEEN ? AND ?
  AND TRY_CAST(longitude AS DOUBLE) BETWEEN ? AND ?
ORDER BY mmsi, time_utc
"""


@dataclass(frozen=True)
class BBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


def area_bbox(area: str, farms: pd.DataFrame, margin: float = MARGIN_DEG) -> BBox:
    """Bounding box of all farms of an area, widened by `margin` degrees."""
    rows = farms[farms["farm_id"].isin(AREAS[area])]
    if len(rows) != len(AREAS[area]):
        raise ValueError(f"{area}: farms missing from farms.csv")
    return BBox(rows["bbox_min_lon"].min() - margin, rows["bbox_min_lat"].min() - margin,
                rows["bbox_max_lon"].max() + margin, rows["bbox_max_lat"].max() + margin)


# --- which files exist ---------------------------------------------------------

def list_daily_files(get: Callable = requests.get) -> dict[date, tuple[str, int]]:
    """Day -> (bucket key, size in bytes) of every daily zip, from the S3 bucket listing."""
    files: dict[date, tuple[str, int]] = {}
    token = None
    while True:
        params = {"list-type": "2"}
        if token:
            params["continuation-token"] = token
        resp = get(BUCKET_URL + "/", params=params, timeout=60)
        resp.raise_for_status()
        xml = resp.text
        for key, size in re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", xml, re.S):
            match = DAILY_KEY.search(key)
            if match:
                files[date.fromisoformat(match.group(1))] = (key, int(size))
        next_token = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", xml)
        if "<IsTruncated>true</IsTruncated>" not in xml or not next_token:
            return files
        token = next_token.group(1)


# --- one day -----------------------------------------------------------------

def download(url: str, path: Path, *, max_attempts: int = 3, sleep: Callable = time.sleep,
             get: Callable = requests.get) -> Path:
    """Stream a large file to disk (via a .part file), retrying on network errors."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    for attempt in range(1, max_attempts + 1):
        try:
            with get(url, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                with part.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=8 << 20):
                        f.write(chunk)
            part.replace(path)
            return path
        except requests.RequestException:
            if attempt == max_attempts:
                raise
            sleep(10 * attempt)
    return path


def filter_zip(zip_path: Path, bbox: BBox, out_path: Path, tmp_dir: Path | None = None,
               log: Callable[[str], None] = lambda m: print(m, flush=True)) -> int:
    """Unpack the day's CSV, keep the rows inside `bbox`, write Parquet. Returns the number of rows kept.

    A few lines in DMA's files are malformed (for example an unquoted comma in a free-text
    field). They are skipped and counted instead of failing the whole day.
    """
    with tempfile.TemporaryDirectory(dir=tmp_dir) as tmp, zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.namelist() if m.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"{zip_path.name}: expected one CSV, found {members}")
        csv_path = Path(zf.extract(members[0], tmp))
        con = duckdb.connect()
        try:
            kept = con.execute(FILTER_SQL, [str(csv_path), CSV_COLUMNS,
                                            bbox.min_lat, bbox.max_lat, bbox.min_lon, bbox.max_lon]).df()
            skipped = con.execute("SELECT count(*) FROM reject_errors").fetchone()[0]
            if skipped:
                log(f"  {zip_path.name}: skipped {skipped} malformed lines")
        finally:
            con.close()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    kept.to_parquet(out_path, index=False)
    return len(kept)


def process_day(day: date, key: str, area: str, bbox: BBox, *, ais_dir: Path = AIS_DIR,
                keep_zip: bool = False, download_file: Callable = download,
                log: Callable[[str], None] = lambda m: print(m, flush=True)) -> int | None:
    """Download, filter and store one day. Skips days that are already done."""
    out = ais_dir / area / f"{day.isoformat()}.parquet"
    if out.exists():
        log(f"{area} {day}: already done")
        return None
    zip_path = ais_dir / "zips" / Path(key).name
    t0 = time.perf_counter()
    if not zip_path.exists():
        download_file(f"{BUCKET_URL}/{key}", zip_path)
    t1 = time.perf_counter()
    rows = filter_zip(zip_path, bbox, out, tmp_dir=ais_dir, log=log)
    if not keep_zip:
        zip_path.unlink()
    log(f"{area} {day}: {rows:,} positions kept (download {t1 - t0:.0f}s, filter {time.perf_counter() - t1:.0f}s)")
    return rows


def load(area: str, start: str | None = None, end: str | None = None, ais_dir: Path = AIS_DIR) -> pd.DataFrame:
    """Stored positions of an area, optionally between start (incl.) and end (excl.), times in UTC."""
    files = sorted((ais_dir / area).glob("*.parquet"))
    if start:
        files = [f for f in files if f.stem >= start]
    if end:
        files = [f for f in files if f.stem < end]
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["time_utc"] = df["time_utc"].dt.tz_localize("UTC")
    return df


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download DMA AIS data and keep the positions near a wind farm area.")
    parser.add_argument("--area", choices=sorted(AREAS), default="horns-rev")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="first day (incl.)")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="last day (excl.)")
    parser.add_argument("--keep-zip", action="store_true", help="keep the downloaded zip files")
    args = parser.parse_args(argv)

    bbox = area_bbox(args.area, pd.read_csv(DATA_DIR / "farms.csv"))
    available = list_daily_files()
    days = [args.start + timedelta(days=i) for i in range((args.end - args.start).days)]
    missing = [d for d in days if d not in available]
    if missing:
        parser.error(f"no daily file for {', '.join(map(str, missing[:5]))}{' ...' if len(missing) > 5 else ''}")
    total_gb = sum(available[d][1] for d in days) / 1e9
    print(f"{args.area}: {len(days)} days, {total_gb:.1f} GB to download, bbox {bbox}", flush=True)
    for day in days:
        process_day(day, available[day][0], args.area, bbox, keep_zip=args.keep_zip)


if __name__ == "__main__":
    main()
