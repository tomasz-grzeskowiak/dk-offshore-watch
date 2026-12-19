"""Offline tests of the validation on another year, on synthetic data."""

import numpy as np
import pandas as pd
import pytest

from dkoffshore import validate, visits, windows


def table(year, hs50=1.45, slope=-6.0, ceiling=0.75, fleet=8, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(f"{year}-03-01", f"{year}-12-31")
    hs = rng.gamma(4, 0.35, len(dates))
    share = ceiling / (1 + np.exp(-slope * (hs - hs50)))
    out = rng.binomial(fleet, share)
    return pd.DataFrame({"date": dates.date, "hs_work_mean": hs, "hs_work_max": hs * 1.1, "wind_work_mean": 8.0,
                         "vessels": out, "fleet_size_month": fleet, "share_out": out / fleet})


def test_the_same_limit_is_confirmed_and_another_one_contradicted():
    same = validate.compare_limits(table(2024, seed=1), table(2025, seed=2), 1.45, n_boot=60)
    assert same["verdict"] == "confirmed"
    assert same["validation"]["hs50_m"] == pytest.approx(1.45, abs=0.1)
    other = validate.compare_limits(table(2024, hs50=2.2, seed=1), table(2025, seed=2), 1.45, n_boot=60)
    assert other["verdict"] == "contradicted" and other["difference_m"] > 0.5


def test_verdict_is_inconclusive_when_the_two_conditions_disagree():
    assert validate.verdict(1.50, 1.46, (0.01, 0.09)) == "inconclusive"     # clearly different, but close
    assert validate.verdict(1.80, 1.46, (-0.1, 0.8)) == "inconclusive"      # far, but too uncertain


def test_only_the_same_calendar_months_are_compared():
    old = table(2025, seed=2)
    january = old.head(31).assign(date=pd.date_range("2025-01-01", periods=31).date, vessels=0)
    result = validate.compare_limits(table(2024, seed=1), pd.concat([january, old]), 1.45, n_boot=2)
    assert result["same_months_analysis_year"]["n_days"] == len(old)


def test_published_curve_is_applied_unchanged():
    new = table(2024, seed=1)
    result = validate.predict_days(new, {"ceiling": 0.75, "intercept": 6.0 * 1.45, "slope": -6.0})
    mae = {m["name"]: m["mae_vessels"] for m in result["models"]}
    assert mae["Wave curve"] < mae["Same as yesterday"]
    assert result["n_days"] == len(new) - 1                                # the first day has no yesterday


def test_high_waves_counts_only_days_above_the_limit():
    new = pd.DataFrame({"hs_work_mean": [1.0, 1.75, 3.0], "vessels": [5, 1, 0], "fleet_size_month": [6, 6, 6]})
    assert validate.high_waves(new) == {"above_m": 1.75, "days": 2, "vessel_days_out": 1, "vessel_days_possible": 12}


def test_another_year_never_overwrites_the_analysis_year():
    local, published = visits.output_paths("horns-rev", visits.ANALYSIS_YEAR)
    other_local, other_published = visits.output_paths("horns-rev", 2024)
    assert published == windows.VISITS_CSV and published != other_published and local != other_local
