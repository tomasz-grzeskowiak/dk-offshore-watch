"""The wind farm dictionary: which Danish offshore wind farms exist, where, and how big.

Two public sources are combined:

- **Turbines** from the Danish Energy Agency's master data register of wind turbines
  (Stamdataregister for vindkraftanlæg, the "Vinddata" Excel file): capacity, grid
  connection date, maker and position of every turbine. Offshore turbines have the
  placement `HAV`. Positions are UTM zone 32N on ETRS89 (EPSG:25832).
- **Farm boundaries and names** from EMODnet Human Activities, WFS layer
  `emodnet:windfarmspoly` (polygons in WGS84, CC BY 4.0).

A farm is an EMODnet polygon in production or under construction that contains
offshore turbines from the register that are still in service. A turbine belongs to
the nearest such polygon if it lies inside it or within `buffer_m` metres of it
(polygon edges are drawn less precisely than turbine positions).

Command line:

    python -m dkoffshore.farms --download   # fetch both sources into data/raw/, then build
    python -m dkoffshore.farms              # build from the files already in data/raw/

Output: data/farms.csv (one row per farm) and data/farms.geojson (boundaries).
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import mapping, shape

from dkoffshore import api
from dkoffshore.privacy import assert_no_identifiers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

# The Danish Energy Agency publishes a new Vinddata file about every two months under a new
# address. Update this URL from the source page when you want a newer register.
ENS_PAGE_URL = "https://ens.dk/analyser-og-statistik/data-oversigt-over-energisektoren"
VINDDATA_URL = "https://ens.dk/media/8748/download"  # "Vinddata (ultimo 10 2026)", uploaded November 2026

EMODNET_WFS_URL = "https://ows.emodnet-humanactivities.eu/wfs"
EMODNET_PARAMS = {
    "SERVICE": "WFS",
    "VERSION": "2.0.0",
    "REQUEST": "GetFeature",
    "TYPENAMES": "emodnet:windfarmspoly",
    "OUTPUTFORMAT": "application/json",
    "SRSNAME": "EPSG:4326",
    "CQL_FILTER": "country='Denmark'",
    # `name` is only returned when asked for explicitly.
    "PROPERTYNAME": "name,n_turbines,power_mw,status,year,updateyear,area_sqkm,the_geom",
}
EMODNET_SOURCE_URL = "https://emodnet.ec.europa.eu/en/human-activities"

RAW_TURBINES = Path("raw/ens/Vinddata.xlsx")
RAW_POLYGONS = Path("raw/emodnet/windfarmspoly_dk.geojson")

BUILT = ("Production", "Construction")

# EMODnet spells some Danish names without æ/ø/å.
NAME_FIXES = {"Samsa": "Samsø", "Rodsand II": "Rødsand II", "Sprogo": "Sprogø"}

# The Vinddata sheet has two title rows, then the header row. Columns by position: some header
# cells do not match their data (the "Kommune" and "Type af placering" labels are swapped),
# so the labels are not used. Monthly production columns follow these and are not needed.
TURBINE_COLUMNS = [
    "gsrn", "park_number", "connected", "decommissioned", "capacity_kw", "rotor_m", "hub_m",
    "make", "model", "placement", "municipality", "cadastral_area", "cadastral_number",
    "utm_x", "utm_y", "coordinate_source",
]

FARM_COLUMNS = [
    "farm_id", "name", "n_turbines", "capacity_mw", "first_grid_date", "last_grid_date",
    "centre_lat", "centre_lon", "bbox_min_lon", "bbox_min_lat", "bbox_max_lon", "bbox_max_lat",
    "area_km2", "turbine_make", "turbine_source_url", "boundary_source_url",
]

_to_utm = Transformer.from_crs("EPSG:4326", "EPSG:25832", always_xy=True)
_to_wgs = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)


def _reproject(geom, transformer: Transformer):
    return shapely.transform(geom, lambda xy: np.column_stack(transformer.transform(xy[:, 0], xy[:, 1])))


def slug(name: str) -> str:
    """'Rødsand II' -> 'rodsand-ii'."""
    ascii_name = unicodedata.normalize("NFKD", name.replace("ø", "o").replace("Ø", "O").replace("æ", "ae")
                                       .replace("Æ", "Ae")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")


# --- download ----------------------------------------------------------------

def download(data_dir: Path = DATA_DIR, fetch: Callable = api.fetch) -> None:
    """Fetch the turbine register and the EMODnet polygons into data/raw/."""
    turbines = data_dir / RAW_TURBINES
    turbines.parent.mkdir(parents=True, exist_ok=True)
    turbines.write_bytes(fetch(VINDDATA_URL, timeout=300).content)
    print(f"saved {turbines.relative_to(data_dir.parent)}")

    polygons = data_dir / RAW_POLYGONS
    polygons.parent.mkdir(parents=True, exist_ok=True)
    polygons.write_bytes(fetch(EMODNET_WFS_URL, EMODNET_PARAMS).content)
    print(f"saved {polygons.relative_to(data_dir.parent)}")


# --- read --------------------------------------------------------------------

def _number(s: pd.Series) -> pd.Series:
    """Danish decimals: '564255,599' -> 564255.599."""
    return pd.to_numeric(s.str.strip().str.replace(",", ".", regex=False), errors="coerce")


def read_turbines(path: Path) -> pd.DataFrame:
    """All turbines from the Vinddata Excel file, with clean types."""
    raw = pd.read_excel(path, header=2, dtype=str)
    df = raw.iloc[:, : len(TURBINE_COLUMNS)].copy()
    df.columns = TURBINE_COLUMNS
    df = df.dropna(subset=["gsrn"])
    for col in ("capacity_kw", "rotor_m", "hub_m", "utm_x", "utm_y"):
        df[col] = _number(df[col])
    for col in ("connected", "decommissioned"):
        df[col] = pd.to_datetime(df[col], errors="coerce").dt.normalize()
    df["placement"] = df["placement"].str.strip().str.upper()
    return df.reset_index(drop=True)


def read_polygons(path: Path) -> list[dict]:
    """EMODnet wind farm polygons: name, status and geometry (WGS84)."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    farms = []
    for feature in doc["features"]:
        if not feature.get("geometry"):
            continue
        props = feature["properties"]
        name = props.get("name") or feature.get("id")
        farms.append({
            "name": NAME_FIXES.get(name, name),
            "status": props.get("status"),
            "geometry": shape(feature["geometry"]),
        })
    return farms


# --- build -------------------------------------------------------------------

def assign_turbines(turbines: pd.DataFrame, polygons: list[dict], buffer_m: float = 500) -> pd.Series:
    """Name of the farm each active offshore turbine belongs to (None for the others)."""
    built = [p for p in polygons if p["status"] in BUILT]
    shapes_utm = [_reproject(p["geometry"], _to_utm) for p in built]
    candidates = turbines[(turbines["placement"] == "HAV") & turbines["decommissioned"].isna()
                          & turbines["utm_x"].notna() & turbines["utm_y"].notna()]
    names = pd.Series(None, index=turbines.index, dtype=object)
    if not built or candidates.empty:
        return names

    points = shapely.points(candidates["utm_x"].to_numpy(), candidates["utm_y"].to_numpy())
    distances = np.column_stack([shapely.distance(g, points) for g in shapes_utm])
    nearest = distances.argmin(axis=1)
    within = distances[np.arange(len(points)), nearest] <= buffer_m
    names[candidates.index] = [built[i]["name"] if ok else None for i, ok in zip(nearest, within)]
    return names


def build_farms(turbines: pd.DataFrame, polygons: list[dict], buffer_m: float = 500,
                log: Callable[[str], None] = print) -> tuple[pd.DataFrame, dict]:
    """The farm table and a GeoJSON FeatureCollection of the farm boundaries."""
    turbines = turbines.assign(farm=assign_turbines(turbines, polygons, buffer_m))

    active_offshore = (turbines["placement"] == "HAV") & turbines["decommissioned"].isna()
    unmatched = turbines[active_offshore & turbines["farm"].isna()]
    if len(unmatched):
        log(f"warning: {len(unmatched)} active offshore turbines are not in any farm polygon")

    by_name = {p["name"]: p for p in polygons if p["status"] in BUILT}
    rows, features = [], []
    for name, group in turbines.dropna(subset=["farm"]).groupby("farm"):
        polygon = by_name[name]["geometry"]
        centre_lon, centre_lat = _to_wgs.transform(group["utm_x"].mean(), group["utm_y"].mean())
        lon, lat = _to_wgs.transform(group["utm_x"].to_numpy(), group["utm_y"].to_numpy())
        min_lon, min_lat, max_lon, max_lat = shapely.union(
            polygon, shapely.multipoints(np.column_stack([lon, lat]))).bounds
        farm_id = slug(name)
        rows.append({
            "farm_id": farm_id,
            "name": name,
            "n_turbines": len(group),
            "capacity_mw": round(group["capacity_kw"].sum() / 1000, 1),
            "first_grid_date": group["connected"].min().date().isoformat(),
            "last_grid_date": group["connected"].max().date().isoformat(),
            "centre_lat": round(centre_lat, 5),
            "centre_lon": round(centre_lon, 5),
            "bbox_min_lon": round(min_lon, 5),
            "bbox_min_lat": round(min_lat, 5),
            "bbox_max_lon": round(max_lon, 5),
            "bbox_max_lat": round(max_lat, 5),
            "area_km2": round(_reproject(polygon, _to_utm).area / 1e6, 1),
            "turbine_make": "; ".join(sorted(group["make"].dropna().unique())),
            "turbine_source_url": ENS_PAGE_URL,
            "boundary_source_url": EMODNET_SOURCE_URL,
        })
        features.append({
            "type": "Feature",
            "properties": {"farm_id": farm_id, "name": name, "capacity_mw": rows[-1]["capacity_mw"],
                           "n_turbines": len(group)},
            "geometry": mapping(shapely.set_precision(polygon, 1e-5)),
        })

    farms = pd.DataFrame(rows, columns=FARM_COLUMNS).sort_values("first_grid_date", ignore_index=True)
    features.sort(key=lambda f: list(farms["farm_id"]).index(f["properties"]["farm_id"]))
    return farms, {"type": "FeatureCollection", "features": features}


def save(farms: pd.DataFrame, geojson: dict, data_dir: Path = DATA_DIR) -> None:
    assert_no_identifiers(farms.columns, "farms")
    farms.to_csv(data_dir / "farms.csv", index=False, lineterminator="\n")
    (data_dir / "farms.geojson").write_text(json.dumps(geojson, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build the Danish offshore wind farm dictionary.")
    parser.add_argument("--download", action="store_true", help="fetch the sources into data/raw/ first")
    parser.add_argument("--buffer-m", type=float, default=500,
                        help="max distance of a turbine outside its farm polygon (default 500 m)")
    args = parser.parse_args(argv)

    if args.download:
        download()
    farms, geojson = build_farms(read_turbines(DATA_DIR / RAW_TURBINES),
                                 read_polygons(DATA_DIR / RAW_POLYGONS), args.buffer_m)
    save(farms, geojson)
    print(f"{len(farms)} farms, {farms['n_turbines'].sum()} turbines, {farms['capacity_mw'].sum():.0f} MW "
          f"-> data/farms.csv, data/farms.geojson")


if __name__ == "__main__":
    main()
