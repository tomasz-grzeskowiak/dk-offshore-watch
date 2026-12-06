"""Offline tests of visits, vessel classes and the publishing rule, on synthetic positions."""

from datetime import date

import pandas as pd
import pytest
from pyproj import Transformer
from shapely.geometry import Polygon, mapping

from dkoffshore import visits

to_wgs = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)
X0, Y0 = 420_000, 6_150_000          # a 2 km square farm near Horns Rev, UTM 32N


def square(x0, y0, size=2_000):
    return Polygon([to_wgs.transform(x, y) for x, y in
                    [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size)]])


GEOJSON = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"farm_id": "farm-a"}, "geometry": mapping(square(X0, Y0))},
    {"type": "Feature", "properties": {"farm_id": "farm-b"}, "geometry": mapping(square(X0 + 10_000, Y0))},
]}


def track(mmsi, start, minutes, x, y, step=5, length=25.0, ship_type="HSC"):
    """Positions every `step` minutes at one place for `minutes`."""
    lon, lat = to_wgs.transform(x, y)
    times = pd.date_range(start, periods=minutes // step + 1, freq=f"{step}min", tz="UTC")
    return pd.DataFrame({"time_utc": times, "mmsi": mmsi, "latitude": lat, "longitude": lon,
                         "length_m": length, "ship_type": ship_type})


@pytest.mark.parametrize("length, ship_type, expected", [
    (25, "HSC", "CTV"), (25, "Cargo", "CTV"), (15, "Passenger", "CTV"), (40, "Other", "CTV"),
    (88, "Other", "SOV"), (45, "Undefined", "SOV"), (88, "Cargo", "other"),
    (25, "Fishing", "other"), (57, "SAR", "other"), (12, "HSC", "other"), (190, "Tanker", "other"),
    (None, "HSC", "other"),
])
def test_vessel_class(length, ship_type, expected):
    assert visits.vessel_class(length, ship_type) == expected


def test_vessels_uses_most_common_values_and_ignores_undefined():
    positions = pd.concat([track(1, "2025-09-01 06:00", 20, X0, Y0, length=25, ship_type="Undefined"),
                           track(1, "2025-09-01 07:00", 5, X0, Y0, length=26, ship_type="Passenger")])
    v = visits.vessels(positions)
    assert v.loc[1, "length_m"] == 25 and v.loc[1, "ship_type"] == "Passenger" and v.loc[1, "vessel_class"] == "CTV"


def test_find_visits_splits_on_gaps_and_farms_and_drops_short_stays():
    zones = visits.farm_zones(GEOJSON, ["farm-a", "farm-b"], buffer_m=0)
    positions = pd.concat([
        track(1, "2025-09-01 06:00", 120, X0 + 1000, Y0 + 1000),      # visit 1: 2 h in farm A
        track(1, "2025-09-01 08:30", 60, X0 + 1000, Y0 + 1000),       # 30 min gap: same visit
        track(1, "2025-09-01 11:00", 60, X0 + 11_000, Y0 + 1000),     # farm B: new visit
        track(1, "2025-09-01 14:00", 60, X0 + 1000, Y0 + 1000),       # back in A after 2 h: new visit
        track(2, "2025-09-01 06:00", 10, X0 + 1000, Y0 + 1000),       # 10 min: passing through
        track(3, "2025-09-01 06:00", 120, X0 + 5000, Y0 + 1000),      # between the farms
    ])
    found = visits.find_visits(positions, zones)
    assert found[["mmsi", "farm_id"]].values.tolist() == [[1, "farm-a"], [1, "farm-b"], [1, "farm-a"]]
    assert found["hours"].round(2).tolist() == [3.5, 1.0, 1.0]


def test_farm_zones_buffer_includes_nearby_positions():
    zones = visits.farm_zones(GEOJSON, ["farm-a"], buffer_m=500)
    positions = track(1, "2025-09-01 06:00", 60, X0 - 300, Y0 + 1000)   # 300 m outside the boundary
    assert len(visits.find_visits(positions, zones)) == 1
    with pytest.raises(ValueError, match="farm-x"):
        visits.farm_zones(GEOJSON, ["farm-x"])


def visit(mmsi, cls, start, end):
    return {"mmsi": mmsi, "vessel_class": cls, "farm_id": "farm-a",
            "start_utc": pd.Timestamp(start, tz="UTC"), "end_utc": pd.Timestamp(end, tz="UTC")}


DAYS = [date(2025, 9, d) for d in (1, 2, 3)]


def test_daily_aggregates_publish_only_classes_with_enough_vessels_and_fill_zero_days():
    found = pd.DataFrame([
        visit(1, "CTV", "2025-09-01 06:00", "2025-09-01 14:00"),
        visit(2, "CTV", "2025-09-01 07:00", "2025-09-01 13:00"),
        visit(3, "CTV", "2025-09-02 06:00", "2025-09-02 08:30"),
        visit(1, "CTV", "2025-09-02 10:00", "2025-09-02 12:00"),
        visit(9, "SOV", "2025-09-01 00:00", "2025-09-03 12:00"),     # one SOV: never published
        *[visit(m, "other", "2025-09-01 06:00", "2025-09-01 09:00") for m in (20, 21, 22)],  # never published
    ])
    agg = visits.daily_aggregates(found, "area-x", DAYS)
    assert list(agg.columns) == visits.AGGREGATE_COLUMNS
    assert set(agg["vessel_class"]) == {"CTV"}
    assert agg[["vessels", "visits", "vessel_hours"]].values.tolist() == [[2, 2, 14.0], [2, 2, 4.5], [0, 0, 0.0]]
    assert (agg["fleet_size_month"] == 3).all() and (agg["area"] == "area-x").all()


def test_daily_aggregates_split_overnight_stays_by_day():
    found = pd.DataFrame([visit(m, "SOV", "2025-09-01 20:00", "2025-09-02 04:00") for m in (1, 2, 3)])
    agg = visits.daily_aggregates(found, "area-x", DAYS)
    assert agg["vessel_hours"].tolist() == [12.0, 12.0, 0.0]
    assert agg["visits"].tolist() == [3, 0, 0] and agg["vessels"].tolist() == [3, 3, 0]


def test_save_aggregates_replaces_the_area_and_refuses_small_cells(tmp_path):
    path = tmp_path / "visits_daily.csv"
    row = {"date": date(2025, 9, 1), "vessel_class": "CTV", "vessels": 2, "visits": 2, "vessel_hours": 14.0,
           "fleet_size_month": 3}
    visits.save_aggregates(pd.DataFrame([{**row, "area": "a"}]), "a", path)
    visits.save_aggregates(pd.DataFrame([{**row, "area": "b"}]), "b", path)
    visits.save_aggregates(pd.DataFrame([{**row, "area": "a", "vessels": 3}]), "a", path)
    saved = pd.read_csv(path)
    assert saved[["area", "vessels"]].values.tolist() == [["a", 3], ["b", 2]]

    with pytest.raises(ValueError, match="fewer than 3"):
        visits.save_aggregates(pd.DataFrame([{**row, "area": "a", "fleet_size_month": 2}]), "a", path)
    with pytest.raises(ValueError, match="mmsi"):
        visits.save_aggregates(pd.DataFrame([{**row, "area": "a", "mmsi": 1}]), "a", path)
