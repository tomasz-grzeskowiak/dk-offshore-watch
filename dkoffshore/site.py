"""Build the data file of the website (site/data/offshore.json) from the published aggregates.

The website shows only what is already published in data/aggregates/ and reports/,
plus the daily weather of the area. It reads no MMSI numbers and no raw files.

Command line:

    python -m dkoffshore.site
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from dkoffshore import ais, validate, windows
from dkoffshore.privacy import assert_no_identifiers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SITE_JSON = ROOT / "site" / "data" / "offshore.json"
FORECAST_JSON = ROOT / "reports" / "forecast.json"


def _records(df: pd.DataFrame) -> list[dict]:
    assert_no_identifiers(df.columns, "site data")
    return json.loads(df.to_json(orient="records", date_format="iso"))


def daily_series(visits_daily: pd.DataFrame, weather_daily: pd.DataFrame, area: str) -> pd.DataFrame:
    """One row per published day: CTVs out, fleet size and the daytime weather."""
    t = windows.activity_table(visits_daily, weather_daily, area)
    t = t[["date", "vessels", "fleet_size_month", "vessel_hours", "hs_work_mean", "hs_work_max", "wind_work_mean"]]
    t = t.rename(columns={"vessels": "ctv_out", "fleet_size_month": "ctv_fleet"})
    t["date"] = t["date"].astype(str)
    return t.round({"hs_work_mean": 2, "hs_work_max": 2, "wind_work_mean": 1})


def build(area: str = "horns-rev") -> dict:
    report = json.loads(windows.REPORT_JSON.read_text(encoding="utf-8"))
    hours = tuple(report["work_hours_utc"])
    farms = pd.read_csv(DATA_DIR / "farms.csv")
    visits_daily = pd.read_csv(windows.VISITS_CSV)
    weather_daily = windows.daily_weather(windows.area_hourly(area), hours)
    by_bin = pd.read_csv(windows.BY_WAVE_CSV)
    workable = pd.read_csv(windows.WORKABLE_CSV)

    farm_cols = ["farm_id", "name", "n_turbines", "capacity_mw", "first_grid_date", "centre_lat", "centre_lon"]
    data = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "area": area,
        "area_name": "Horns Rev I–III",
        "area_farms": ais.AREAS[area],
        "report": {k: report[k] for k in ("months", "work_hours_utc", "correlation_vessels_vs", "hs50_m",
                                          "hs50_ci95_m", "public_ctv_limit_m", "public_source",
                                          "share_out_at_public_limit", "unreliable_wave_farms", "hs50_by_season")},
        "fit": {k: report["fits"]["hs_work_mean"][k] for k in ("ceiling", "intercept", "slope", "n_days", "n_vessel_days")},
        "hs50_max_m": round(report["fits"]["hs_work_max"]["x50"], 2),
        "farms": _records(farms[farm_cols]),
        "by_wave": _records(by_bin.drop(columns=["area", "vessel_class"])),
        "daily": _records(daily_series(visits_daily, weather_daily, area)),
        "workable": _records(workable),
    }
    if FORECAST_JSON.exists():
        data["forecast"] = json.loads(FORECAST_JSON.read_text(encoding="utf-8"))
    if validate.REPORT_JSON.exists():
        data["validation"] = json.loads(validate.REPORT_JSON.read_text(encoding="utf-8"))
    return data


def main() -> None:
    data = build()
    SITE_JSON.parent.mkdir(parents=True, exist_ok=True)
    SITE_JSON.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(data['daily'])} days, {len(data['workable'])} workable-day rows -> "
          f"{SITE_JSON.relative_to(ROOT).as_posix()} ({SITE_JSON.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
