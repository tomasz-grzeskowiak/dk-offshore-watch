"""Time series on disk: one CSV per month (by UTC time) in a folder.

    data/weather/horns-rev-i/2023-01.csv

CSV keeps the files readable on GitHub and the diffs small when only the latest
month changes. New rows replace stored rows with the same time, so downloading a
period again never creates duplicates.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

TIME_COL = "time_utc"
TIME_FORMAT = "%Y-%m-%dT%H:%MZ"


def _read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df[TIME_COL] = pd.to_datetime(df[TIME_COL], utc=True)
    return df


def save(df: pd.DataFrame, folder: Path, float_format: str = "%.2f") -> list[Path]:
    """Merge `df` (with a UTC `time_utc` column) into the monthly files in `folder`."""
    if df.empty:
        return []
    written = []
    months = df[TIME_COL].dt.tz_convert(None).dt.to_period("M")
    for month, part in df.groupby(months):
        path = folder / f"{month}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            part = pd.concat([_read(path), part], ignore_index=True)
        part = part.drop_duplicates(subset=[TIME_COL], keep="last").sort_values(TIME_COL)
        part.to_csv(path, index=False, date_format=TIME_FORMAT, float_format=float_format, lineterminator="\n")
        written.append(path)
    return written


def load(folder: Path, start: str | pd.Timestamp | None = None,
         end: str | pd.Timestamp | None = None) -> pd.DataFrame:
    """All rows stored in `folder`, optionally between start (incl.) and end (excl.), in UTC."""
    files = sorted(folder.glob("*.csv"))
    if not files:
        return pd.DataFrame(columns=[TIME_COL])
    df = pd.concat([_read(p) for p in files], ignore_index=True)
    if start is not None:
        df = df[df[TIME_COL] >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        df = df[df[TIME_COL] < pd.Timestamp(end, tz="UTC")]
    return df.sort_values(TIME_COL).reset_index(drop=True)
