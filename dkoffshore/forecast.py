"""Optional step B7: "how many crew transfer vessels will go out tomorrow?"

A small model predicts the share of the CTV fleet of an area that visits the farms on a
day, from that day's weather over the working hours. It is compared with simple
baselines on months it has not seen (split by time, never at random):

- **Yesterday:** the same number of vessels as the day before.
- **Wave limit:** the calm-weather share of the fleet goes out when the daytime mean wave
  height is below the limit fitted on the training months (step B5), nobody otherwise.
- **Waves only:** the logistic curve of step B5, fitted on the training months.
- **Model:** a logistic regression (one observation per vessel and day) on the daytime
  mean and maximum wave height, the mean wind, the hours of daylight, the weekend and
  yesterday's share out.

Limitation: the weather of the day is the modelled weather, not a forecast made the day
before. The errors here are therefore a best case for a real next-day forecast.

Command line:

    python -m dkoffshore.forecast --area horns-rev --test-from 2025-09-01

Output: reports/forecast.json (also shown on the website).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from dkoffshore import windows

ROOT = Path(__file__).resolve().parents[1]
FORECAST_JSON = ROOT / "reports" / "forecast.json"
DEFAULT_TEST_FROM = "2025-09-01"
FEATURES = ["hs_work_mean", "hs_work_max", "wind_work_mean", "daylight_h", "weekend", "share_out_yesterday"]
LATITUDE = 55.6   # Horns Rev


def daylight_hours(dates, latitude: float = LATITUDE) -> np.ndarray:
    """Hours with the sun above the horizon (geometric, no refraction), from Cooper's declination formula."""
    day_of_year = pd.to_datetime(pd.Series(dates)).dt.day_of_year.to_numpy()
    declination = np.radians(23.44) * np.sin(2 * np.pi * (284 + day_of_year) / 365)
    cos_hour_angle = np.clip(-np.tan(np.radians(latitude)) * np.tan(declination), -1, 1)
    return 2 * np.degrees(np.arccos(cos_hour_angle)) / 15


def add_features(table: pd.DataFrame) -> pd.DataFrame:
    """Weekend flag and yesterday's share out (only when yesterday is in the table)."""
    t = table.sort_values("date").reset_index(drop=True).copy()
    dates = pd.to_datetime(t["date"])
    t["weekend"] = (dates.dt.day_of_week >= 5).astype(float)
    t["daylight_h"] = daylight_hours(dates)
    prev = t[["date", "share_out", "vessels"]].copy()
    prev["date"] = (pd.to_datetime(prev["date"]) + pd.Timedelta(days=1)).dt.date
    prev = prev.rename(columns={"share_out": "share_out_yesterday", "vessels": "vessels_yesterday"})
    t["date"] = dates.dt.date
    return t.merge(prev, on="date", how="left")


def _grouped(x: np.ndarray, out: np.ndarray, possible: np.ndarray):
    xs = np.vstack([x, x])
    ys = np.concatenate([np.ones(len(x)), np.zeros(len(x))])
    ws = np.concatenate([out, possible - out]).astype(float)
    keep = ws > 0
    return xs[keep], ys[keep], ws[keep]


class ShareModel:
    """Logistic regression of the share of the fleet out on a few features."""

    def __init__(self, features: list[str]):
        self.features = features
        self.scaler = StandardScaler()
        self.model = LogisticRegression(C=1.0, max_iter=1000)

    def fit(self, t: pd.DataFrame) -> "ShareModel":
        x = self.scaler.fit_transform(t[self.features].to_numpy(float))
        xs, ys, ws = _grouped(x, t["vessels"].to_numpy(float), t["fleet_size_month"].to_numpy(float))
        self.model.fit(xs, ys, sample_weight=ws)
        return self

    def predict_share(self, t: pd.DataFrame) -> np.ndarray:
        return self.model.predict_proba(self.scaler.transform(t[self.features].to_numpy(float)))[:, 1]

    def coefficients(self) -> dict[str, float]:
        """Change in log-odds per standard deviation of each feature."""
        return {f: round(float(c), 3) for f, c in zip(self.features, self.model.coef_[0])}


def scores(t: pd.DataFrame, share: np.ndarray) -> dict:
    """Mean absolute error in vessels, and how often the 'most of the fleet goes out' call is right."""
    predicted = share * t["fleet_size_month"].to_numpy(float)
    actual = t["vessels"].to_numpy(float)
    return {"mae_vessels": round(float(np.mean(np.abs(predicted - actual))), 3),
            "accuracy_majority": round(float(np.mean((share >= 0.5) == (t["share_out"].to_numpy() >= 0.5))), 3)}


def evaluate(table: pd.DataFrame, test_from: str) -> dict:
    """Fit on days before `test_from`, score every method on the days from it."""
    t = add_features(table).dropna(subset=["share_out_yesterday"])
    cut = pd.Timestamp(test_from).date()
    train, test = t[t["date"] < cut], t[t["date"] >= cut]
    if len(train) < 30 or len(test) < 10:
        raise ValueError(f"too few days to evaluate: {len(train)} train, {len(test)} test")

    limit = windows.fit_threshold(train, n_boot=0)
    model = ShareModel(FEATURES).fit(train)
    methods = {
        "Yesterday": test["share_out_yesterday"].to_numpy(float),
        f"Wave limit ({limit['x50']:.2f} m)": limit["ceiling"] * (test["hs_work_mean"] < limit["x50"]).to_numpy(float),
        "Waves only (logistic curve)": windows.share_out_probability(limit, test["hs_work_mean"].to_numpy(float)),
        "Model (waves, wind, daylight, weekend, yesterday)": model.predict_share(test),
    }
    rows = [{"name": name, **scores(test, share)} for name, share in methods.items()]
    return {
        "train": [str(train["date"].min()), str(train["date"].max())], "n_train_days": int(len(train)),
        "test": [str(test["date"].min()), str(test["date"].max())], "n_test_days": int(len(test)),
        "train_wave_limit_m": round(limit["x50"], 2),
        "model_coefficients_per_sd": model.coefficients(),
        "models": rows,
        "daily_test": [{"date": str(d), "actual": int(a), "model": round(float(p * f), 2)}
                       for d, a, p, f in zip(test["date"], test["vessels"], methods["Model (waves, wind, daylight, weekend, yesterday)"],
                                             test["fleet_size_month"])],
    }


def summary(result: dict) -> tuple[str, str]:
    rows = {r["name"]: r for r in result["models"]}
    best = min(result["models"], key=lambda r: r["mae_vessels"])
    yesterday = rows["Yesterday"]
    text = (f"Trained on {result['n_train_days']} days ({result['train'][0]} to {result['train'][1]}) and tested on "
            f"the {result['n_test_days']} days after it ({result['test'][0]} to {result['test'][1]}). "
            f"The best method, <b>{best['name'].lower()}</b>, is off by {best['mae_vessels']:.1f} vessels a day on average, "
            f"against {yesterday['mae_vessels']:.1f} for \"same as yesterday\".")
    note = ("Best case: the weather of each test day is the modelled weather of that day, not a forecast made the "
            "evening before. A real next-day forecast would do somewhat worse.")
    return text, note


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Next-day CTV activity against simple baselines.")
    parser.add_argument("--area", default="horns-rev")
    parser.add_argument("--test-from", default=DEFAULT_TEST_FROM, help="first day of the test period")
    args = parser.parse_args(argv)

    report = json.loads(windows.REPORT_JSON.read_text(encoding="utf-8"))
    weather_daily = windows.daily_weather(windows.area_hourly(args.area), tuple(report["work_hours_utc"]))
    table = windows.activity_table(pd.read_csv(windows.VISITS_CSV), weather_daily, args.area)
    result = evaluate(table, args.test_from)
    result["summary_html"], result["note"] = summary(result)
    result["area"] = args.area
    FORECAST_JSON.parent.mkdir(parents=True, exist_ok=True)
    FORECAST_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in result["models"]:
        print(f"  {r['name']:45s} MAE {r['mae_vessels']:.2f} vessels, majority call right {r['accuracy_majority']:.0%}")
    print(f"-> {FORECAST_JSON.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
