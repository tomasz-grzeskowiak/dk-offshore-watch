"""Offline tests of the weather-window step on synthetic data."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from dkoffshore import windows


def hourly(days, hs_by_day, wind=8.0):
    """Hourly weather for whole days; the wave height is constant within a day."""
    times = pd.date_range(days[0], periods=24 * len(days), freq="h", tz="UTC")
    hs = np.repeat(hs_by_day, 24)
    return pd.DataFrame({"time_utc": times, "wave_height_m": hs, "wind_speed_10m_ms": wind})


def test_work_hours_from_first_and_last_visit_of_each_vessel_day():
    t = lambda s: pd.Timestamp(s, tz="UTC")
    v = pd.DataFrame({
        "mmsi": [1, 1, 2, 3],
        "vessel_class": ["CTV", "CTV", "CTV", "SOV"],
        "start_utc": [t("2025-09-01 06:10"), t("2025-09-01 11:00"), t("2025-09-01 07:00"), t("2025-09-01 00:00")],
        "end_utc": [t("2025-09-01 09:00"), t("2025-09-01 13:40"), t("2025-09-01 14:20"), t("2025-09-01 23:59")],
    })
    assert windows.work_hours(v, low=0, high=1) == (6, 15)        # the SOV is ignored
    assert windows.work_hours(v.iloc[3:]) == windows.DEFAULT_WORK_HOURS_UTC


def test_daily_weather_uses_only_the_working_hours():
    df = hourly([date(2025, 9, 1)], [1.0])
    df.loc[df["time_utc"].dt.hour == 3, "wave_height_m"] = 9.0       # night storm: ignored
    df.loc[df["time_utc"].dt.hour == 10, "wave_height_m"] = 2.0
    out = windows.daily_weather(df, (5, 15))
    assert out["date"].tolist() == [date(2025, 9, 1)]
    assert out["hs_work_mean"].iloc[0] == pytest.approx(1.1)          # nine hours of 1 m, one of 2 m
    assert out["hs_work_max"].iloc[0] == 2.0


def test_area_hourly_averages_the_farms():
    def fake_load(farm, start, end):
        value = {"horns-rev-i": 1.0, "horns-rev-ii": 2.0, "horns-rev-iii": 3.0}[farm]
        return hourly([date(2025, 9, 1)], [value])
    out = windows.area_hourly("horns-rev", load=fake_load)
    assert len(out) == 24 and (out["wave_height_m"] == 2.0).all()


def synthetic_table(hs50=1.4, slope=-5.0, fleet=10, ceiling=1.0):
    hs = np.round(np.arange(0.2, 3.2, 0.05), 2)
    share = ceiling / (1 + np.exp(-(slope * (hs - hs50))))
    return pd.DataFrame({"date": pd.date_range("2025-01-01", periods=len(hs)).date, "hs_work_mean": hs,
                         "vessels": np.round(share * fleet).astype(int), "fleet_size_month": fleet})


def test_fit_threshold_recovers_the_wave_height_where_half_go_out():
    fit = windows.fit_threshold(synthetic_table(), n_boot=50)
    assert fit["x50"] == pytest.approx(1.4, abs=0.05)
    assert fit["slope"] < 0
    low, high = fit["x50_ci95"]
    assert low < fit["x50"] < high
    assert windows.share_out_probability(fit, fit["x50"]) == pytest.approx(fit["ceiling"] / 2)


def test_fit_threshold_keeps_less_work_apart_from_the_wave_limit():
    fit = windows.fit_threshold(synthetic_table(fleet=40, ceiling=0.6), n_boot=0)
    assert fit["ceiling"] == pytest.approx(0.6, abs=0.03)
    assert fit["x50"] == pytest.approx(1.4, abs=0.08)


def test_activity_table_joins_counts_and_weather_for_one_class():
    visits = pd.DataFrame({"date": ["2025-09-01", "2025-09-01", "2025-09-02"], "area": "horns-rev",
                           "vessel_class": ["CTV", "SOV", "CTV"], "vessels": [6, 3, 2],
                           "visits": [6, 3, 2], "vessel_hours": [40.0, 30.0, 9.0], "fleet_size_month": [8, 3, 8]})
    weather_daily = pd.DataFrame({"date": [date(2025, 9, 1), date(2025, 9, 2)],
                                  "hs_work_mean": [0.8, 2.1], "hs_work_max": [1.0, 2.5], "wind_work_mean": [5, 12]})
    t = windows.activity_table(visits, weather_daily, "horns-rev")
    assert t["share_out"].tolist() == [0.75, 0.25]
    assert set(t["vessel_class"]) == {"CTV"}


def test_share_by_bin_adds_up_vessel_days():
    t = pd.DataFrame({"date": [1, 2, 3], "hs_work_mean": [0.1, 0.2, 1.3], "vessels": [5, 3, 0],
                      "fleet_size_month": [5, 5, 5]})
    out = windows.share_by_bin(t, "horns-rev", bin_m=0.25)
    assert out["hs_from_m"].tolist() == [0.0, 1.25]
    assert out["days"].tolist() == [2, 1]
    assert out["share_out"].tolist() == [0.8, 0.0]
    assert list(out.columns) == windows.BY_WAVE_COLUMNS


def test_workable_days_monthly_per_threshold_with_year_spread_and_reliability_flag():
    days = list(pd.date_range("2022-01-01", "2022-01-04").date) + list(pd.date_range("2023-01-01", "2023-01-04").date)
    daily = pd.DataFrame({"date": days, "hs_work_mean": [0.5, 1.0, 2.0, 3.0, 0.5, 0.5, 0.5, 2.0]})
    out = windows.workable_days_monthly({"thor": daily, "ronland": daily}, {"data": 1.2, "public": 1.5})
    row = out[(out["farm_id"] == "thor") & (out["threshold"] == "data")].iloc[0]
    assert (row["month"], row["days"], row["workable_days"], row["share"]) == (1, 8, 5, 0.625)
    assert (row["share_min_year"], row["share_max_year"]) == (0.5, 0.75)
    assert bool(row["wave_data_reliable"]) is True
    assert not out[out["farm_id"] == "ronland"]["wave_data_reliable"].any()


def test_fit_by_season_skips_seasons_with_too_few_days():
    t = synthetic_table()                       # 60 days from 1 January: winter and early spring
    out = windows.fit_by_season(t, min_days=25, n_boot=20)
    assert list(out) == ["Winter (Dec-Feb)"]
    assert out["Winter (Dec-Feb)"]["n_days"] == 59
