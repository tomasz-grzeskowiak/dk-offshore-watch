"""Offline tests of the farm dictionary on small synthetic files shaped like the real ones."""

import json

import pandas as pd
import pytest
from pyproj import Transformer
from shapely.geometry import Polygon, mapping

from dkoffshore import farms

to_wgs = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)

# A 2 km x 2 km square near Horns Rev, in UTM 32N metres.
X0, Y0 = 420_000, 6_150_000


def square_wgs(x0, y0, size=2_000):
    corners = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size)]
    return Polygon([to_wgs.transform(x, y) for x, y in corners])


def turbine(gsrn, x, y, kw="8000", placement="HAV", connected="2019-01-01", decommissioned=None, make="Maker A"):
    return {"gsrn": gsrn, "park_number": "P1", "connected": connected, "decommissioned": decommissioned,
            "capacity_kw": kw, "rotor_m": "164", "hub_m": "105", "make": make, "model": "M",
            "placement": placement, "municipality": "561 - Esbjerg", "cadastral_area": None,
            "cadastral_number": None, "utm_x": str(x).replace(".", ","), "utm_y": str(y).replace(".", ","),
            "coordinate_source": "SDFE2018"}


@pytest.fixture
def raw_files(tmp_path):
    rows = [
        turbine("1", X0 + 500, Y0 + 500, connected="2019-03-01"),
        turbine("2", X0 + 1500.5, Y0 + 1500, kw="8300,5", connected="2019-05-01", make="Maker B"),
        turbine("3", X0 + 2300, Y0 + 1000, connected="2019-04-01"),            # 300 m outside: still in
        turbine("4", X0 + 1000, Y0 + 1000, placement="LAND"),                  # onshore: ignored
        turbine("5", X0 + 1000, Y0 + 900, decommissioned="2020-01-01"),        # removed: ignored
        turbine("6", X0 + 50_000, Y0, connected="2020-01-01"),                 # far from any farm
    ]
    # Like the real file: two title rows, then a header row whose labels are partly wrong,
    # then monthly production columns after the turbine data.
    table = pd.DataFrame(rows)
    table.columns = [f"label {i}" for i in range(len(table.columns))]
    table["2023-01"] = "1000,5"
    path = tmp_path / "Vinddata.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame([["Stamdata"], [None]]).to_excel(writer, header=False, index=False)
        table.to_excel(writer, startrow=2, index=False)

    polygons = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": "windfarmspoly.1", "geometry": mapping(square_wgs(X0, Y0)),
         "properties": {"name": "Rodsand II", "status": "Production"}},
        {"type": "Feature", "id": "windfarmspoly.2", "geometry": mapping(square_wgs(X0 - 1_000, Y0 - 1_000, 5_000)),
         "properties": {"name": "Big Plan", "status": "Planned"}},
        {"type": "Feature", "id": "windfarmspoly.3", "geometry": None,
         "properties": {"name": "No Shape", "status": "Production"}},
    ]}
    geo = tmp_path / "polys.geojson"
    geo.write_text(json.dumps(polygons), encoding="utf-8")
    return path, geo


def test_read_turbines_uses_positions_and_danish_decimals(raw_files):
    df = farms.read_turbines(raw_files[0])
    assert list(df.columns) == farms.TURBINE_COLUMNS
    assert len(df) == 6
    assert df.loc[1, "capacity_kw"] == 8300.5
    assert df.loc[1, "utm_x"] == X0 + 1500.5
    assert df.loc[0, "connected"] == pd.Timestamp("2019-03-01")
    assert df.loc[4, "decommissioned"] == pd.Timestamp("2020-01-01")


def test_read_polygons_fixes_names_and_skips_missing_geometry(raw_files):
    polys = farms.read_polygons(raw_files[1])
    assert [p["name"] for p in polys] == ["Rødsand II", "Big Plan"]


def test_build_farms_counts_active_offshore_turbines_only(raw_files):
    turbines = farms.read_turbines(raw_files[0])
    messages = []
    table, geojson = farms.build_farms(turbines, farms.read_polygons(raw_files[1]), log=messages.append)

    assert list(table.columns) == farms.FARM_COLUMNS
    assert len(table) == 1
    row = table.iloc[0]
    assert row["farm_id"] == "rodsand-ii" and row["name"] == "Rødsand II"
    assert row["n_turbines"] == 3                      # 1, 2 and 3 (300 m outside the polygon)
    assert row["capacity_mw"] == 24.3                  # 8 + 8.3005 + 8
    assert (row["first_grid_date"], row["last_grid_date"]) == ("2019-03-01", "2019-05-01")
    assert row["turbine_make"] == "Maker A; Maker B"
    assert row["area_km2"] == pytest.approx(4.0, abs=0.1)
    assert messages == ["warning: 1 active offshore turbines are not in any farm polygon"]

    # the bounding box also covers turbine 3, which is outside the polygon
    lon3, _ = to_wgs.transform(X0 + 2300, Y0 + 1000)
    assert row["bbox_max_lon"] >= round(lon3, 5)
    assert row["bbox_min_lat"] < row["centre_lat"] < row["bbox_max_lat"]

    assert [f["properties"]["farm_id"] for f in geojson["features"]] == ["rodsand-ii"]
    assert geojson["features"][0]["geometry"]["type"] == "Polygon"


def test_turbine_beyond_buffer_is_not_assigned(raw_files):
    turbines = farms.read_turbines(raw_files[0])
    table, _ = farms.build_farms(turbines, farms.read_polygons(raw_files[1]), buffer_m=200, log=lambda m: None)
    assert table.iloc[0]["n_turbines"] == 2


def test_save_writes_csv_and_geojson(raw_files, tmp_path):
    table, geojson = farms.build_farms(farms.read_turbines(raw_files[0]), farms.read_polygons(raw_files[1]),
                                       log=lambda m: None)
    farms.save(table, geojson, data_dir=tmp_path)
    assert pd.read_csv(tmp_path / "farms.csv")["farm_id"].tolist() == ["rodsand-ii"]
    assert json.loads((tmp_path / "farms.geojson").read_text(encoding="utf-8"))["features"][0]["properties"]["name"] == "Rødsand II"


@pytest.mark.parametrize("name, expected", [
    ("Rødsand II", "rodsand-ii"), ("Horns Rev III", "horns-rev-iii"), ("Avedøre Holme", "avedore-holme"),
    ("Kriegers Flak K2-K3", "kriegers-flak-k2-k3"), ("Tunø Knob", "tuno-knob"),
])
def test_slug(name, expected):
    assert farms.slug(name) == expected


def test_download_saves_both_sources(tmp_path):
    calls = []

    class Answer:
        content = b"bytes"

    def fake_fetch(url, params=None, **kwargs):
        calls.append(url)
        return Answer()

    farms.download(tmp_path, fetch=fake_fetch)
    assert calls == [farms.VINDDATA_URL, farms.EMODNET_WFS_URL]
    assert (tmp_path / farms.RAW_TURBINES).read_bytes() == b"bytes"
    assert (tmp_path / farms.RAW_POLYGONS).exists()
