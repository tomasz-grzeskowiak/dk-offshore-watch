"""Only aggregated data may be committed: no MMSI, IMO, call signs or vessel names."""

import json
from pathlib import Path

import pandas as pd
import pytest

from dkoffshore.privacy import assert_no_identifiers, identifying_columns, scan

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


@pytest.mark.parametrize("folder", ["data", "site", "reports"])
def test_committed_data_has_no_vessel_identifiers(folder):
    assert scan(ROOT / folder) == {}


def test_scan_reads_keys_at_any_depth_of_a_json_file(tmp_path):
    (tmp_path / "site.json").write_text(json.dumps({"daily": [{"date": "2025-09-01", "MMSI": 1}]}))
    assert scan(tmp_path) == {"site.json": ["MMSI"]}


def test_published_visit_counts_cover_at_least_three_vessels():
    path = DATA_DIR / "aggregates" / "visits_daily.csv"
    if path.exists():
        assert (pd.read_csv(path)["fleet_size_month"] >= 3).all()


def test_identifying_columns_ignores_case_and_separators():
    cols = ["date", "farm", "vessel_class", "visits", "MMSI", "Ship Name", "IMO-number", "Callsign"]
    assert identifying_columns(cols) == ["MMSI", "Ship Name", "IMO-number", "Callsign"]


def test_farm_and_class_columns_are_allowed():
    assert identifying_columns(["name", "farm", "vessel_class", "capacity_mw", "owner"]) == []


def test_assert_no_identifiers_raises():
    with pytest.raises(ValueError, match="mmsi"):
        assert_no_identifiers(["date", "mmsi"], "visits")


def test_scan_finds_identifiers_in_csv_geojson_and_parquet_but_skips_raw(tmp_path):
    (tmp_path / "aggregates").mkdir()
    (tmp_path / "raw").mkdir()
    pd.DataFrame({"date": ["2024-01-01"], "visits": [3]}).to_csv(tmp_path / "aggregates" / "ok.csv", index=False)
    pd.DataFrame({"date": ["2024-01-01"], "mmsi": [1]}).to_csv(tmp_path / "aggregates" / "bad.csv", index=False)
    pd.DataFrame({"mmsi": [1]}).to_parquet(tmp_path / "aggregates" / "bad.parquet")
    pd.DataFrame({"mmsi": [1]}).to_csv(tmp_path / "raw" / "ais.csv", index=False)
    geo = {"type": "FeatureCollection",
           "features": [{"type": "Feature", "geometry": None, "properties": {"name": "X", "ShipName": "Y"}}]}
    (tmp_path / "tracks.geojson").write_text(json.dumps(geo), encoding="utf-8")

    assert scan(tmp_path) == {
        "aggregates/bad.csv": ["mmsi"],
        "aggregates/bad.parquet": ["mmsi"],
        "tracks.geojson": ["ShipName"],
    }
