"""Offline tests of the next-day model on synthetic days."""

import numpy as np
import pandas as pd
import pytest

from dkoffshore import forecast


def synthetic_days(n=120, fleet=8, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-01-01", periods=n).date
    hs = rng.gamma(3, 0.45, n)
    share = 1 / (1 + np.exp(5 * (hs - 1.4)))
    vessels = rng.binomial(fleet, share)
    return pd.DataFrame({"date": dates, "vessels": vessels, "fleet_size_month": fleet, "share_out": vessels / fleet,
                         "hs_work_mean": hs, "hs_work_max": hs * 1.2, "wind_work_mean": 4 + 3 * hs})


def test_add_features_uses_only_the_day_before():
    t = synthetic_days(5).drop(index=2)                     # a missing day
    out = forecast.add_features(t)
    assert pd.isna(out["share_out_yesterday"].iloc[0])
    assert out["share_out_yesterday"].iloc[1] == t["share_out"].iloc[0]
    assert pd.isna(out["share_out_yesterday"].iloc[2])      # day 4 follows a gap
    assert set(out["weekend"]) <= {0.0, 1.0}


def test_scores():
    t = pd.DataFrame({"vessels": [4, 0], "fleet_size_month": [8, 8], "share_out": [0.5, 0.0]})
    s = forecast.scores(t, np.array([0.75, 0.625]))     # 6 vs 4 vessels (right call), 5 vs 0 (wrong call)
    assert s == {"mae_vessels": 3.5, "accuracy_majority": 0.5}


def test_evaluate_splits_by_time_and_beats_yesterday_on_weather_driven_days():
    result = forecast.evaluate(synthetic_days(), "2025-03-15")
    assert result["train"][1] < "2025-03-15" <= result["test"][0]
    rows = {r["name"].split(" (")[0]: r for r in result["models"]}
    assert rows["Model with more inputs"]["mae_vessels"] < rows["Same as yesterday"]["mae_vessels"]
    assert rows["Wave curve"]["mae_vessels"] < rows["Same as yesterday"]["mae_vessels"]
    assert result["train_wave_limit_m"] == pytest.approx(1.4, abs=0.2)
    assert len(result["daily_test"]) == result["n_test_days"]


def test_evaluate_refuses_too_short_periods():
    with pytest.raises(ValueError):
        forecast.evaluate(synthetic_days(20), "2025-01-10")


def test_daylight_hours_at_horns_rev():
    winter, summer = forecast.daylight_hours(["2025-12-21", "2025-06-21"])
    assert 6.5 < winter < 7.3 and 17 < summer < 17.6     # geometric, without refraction
