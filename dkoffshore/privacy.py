"""Guard against publishing data that identifies single vessels.

The repository and the website hold aggregated data only: counts per farm, vessel
class and time. Raw AIS data and any table with vessel identifiers stay in
`data/raw/`, which git ignores. This module checks the column names of every data
file that could be committed, and the tests run it on the whole `data/` folder.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

# Column names (lower case, without spaces, dashes or underscores) that identify a vessel.
FORBIDDEN_COLUMNS = frozenset({
    "mmsi", "imo", "imonumber", "callsign",
    "vesselname", "shipname", "vessel", "ship", "vesselid", "shipid",
})

# Never scanned: kept out of git by .gitignore.
IGNORED_DIRS = frozenset({"raw"})


def _normalise(column: str) -> str:
    return "".join(ch for ch in column.lower() if ch.isalnum())


def identifying_columns(columns: Iterable[str]) -> list[str]:
    """The columns whose names identify a vessel."""
    return [c for c in columns if _normalise(c) in FORBIDDEN_COLUMNS]


def assert_no_identifiers(columns: Iterable[str], what: str = "table") -> None:
    """Raise ValueError if any column identifies a vessel. Call this before writing data to `data/`."""
    bad = identifying_columns(columns)
    if bad:
        raise ValueError(f"{what} has vessel identifiers {bad}; only aggregated data may leave data/raw/")


def _json_keys(doc) -> set[str]:
    """Every key at any depth of a JSON document (GeoJSON properties included)."""
    if isinstance(doc, dict):
        return set(doc).union(*(_json_keys(v) for v in doc.values()))
    if isinstance(doc, list):
        return set().union(*(_json_keys(v) for v in doc))
    return set()


def _columns(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as f:
            return next(csv.reader(f), [])
    if suffix in {".json", ".geojson"}:
        return sorted(_json_keys(json.loads(path.read_text(encoding="utf-8"))))
    if suffix == ".parquet":
        import pyarrow.parquet as pq

        return pq.read_schema(path).names
    return []


def scan(data_dir: Path) -> dict[str, list[str]]:
    """Map each data file outside data/raw/ that has vessel identifiers to those columns."""
    found: dict[str, list[str]] = {}
    for path in sorted(data_dir.rglob("*")):
        if not path.is_file() or IGNORED_DIRS & set(path.relative_to(data_dir).parts[:-1]):
            continue
        bad = identifying_columns(_columns(path))
        if bad:
            found[path.relative_to(data_dir).as_posix()] = bad
    return found
