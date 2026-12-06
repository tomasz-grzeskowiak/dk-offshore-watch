"""Offline test of the website data builder."""

from datetime import date

import pandas as pd

from dkoffshore import site


def test_daily_series_has_one_row_per_published_day_and_no_identifiers():
    visits = pd.DataFrame({"date": ["2025-09-01", "2025-09-02", "2025-09-01"], "area": "horns-rev",
                           "vessel_class": ["CTV", "CTV", "SOV"], "vessels": [5, 0, 3], "visits": [5, 0, 3],
                           "vessel_hours": [40.0, 0.0, 70.0], "fleet_size_month": [7, 7, 3]})
    weather = pd.DataFrame({"date": [date(2025, 9, 1), date(2025, 9, 2)], "hs_work_mean": [0.812, 2.3],
                            "hs_work_max": [1.0, 2.9], "wind_work_mean": [4.44, 13.0]})
    out = site.daily_series(visits, weather, "horns-rev")
    assert out["date"].tolist() == ["2025-09-01", "2025-09-02"]
    assert out["ctv_out"].tolist() == [5, 0] and out["ctv_fleet"].tolist() == [7, 7]
    assert out["hs_work_mean"].iloc[0] == 0.81 and out["wind_work_mean"].iloc[0] == 4.4
    assert "mmsi" not in out.columns
