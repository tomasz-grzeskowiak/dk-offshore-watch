"""Does the wave limit of 2025 hold in another year? Validation on March-December 2024.

The curve of `dkoffshore.windows` is fitted on 2025 at Horns Rev and stays as it is. The
daily files of the Danish Maritime Authority start in March 2024, so the validation period
is 1 March to 31 December 2024. Those days were not used for any choice in this project.

The plan, written before the 2024 data was looked at:

1. **Is the limit the same?** Fit the same curve on 2024 and compare its limit with the
   one of the *same months* of 2025 (the limit and the amount of work differ a little by
   season). The 95 % interval of the difference comes from a bootstrap over days in both
   years. The limit counts as confirmed if that interval contains zero and the 2024 limit
   is within `TOLERANCE_M` of the published one; as contradicted if the interval excludes
   zero and the limit is further away than that; otherwise as inconclusive.
2. **Does the curve predict the days?** Apply the unchanged 2025 curve to the waves of each
   2024 day and compare with the boats that went out, next to "same as yesterday".
3. **Does anybody go out in high waves?** Share out above a mean wave height of 1.75 m.

The working hours and all other settings are those of 2025. 2024 lies before 2025: this is
a test on another year, not a forecast of the future.

Command line:

    python -m dkoffshore.visits --area horns-rev --year 2024
    python -m dkoffshore.validate

Output: reports/validation_2024.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from dkoffshore import forecast, visits, windows

ROOT = Path(__file__).resolve().parents[1]
VALIDATION_YEAR = 2024
REPORT_JSON = ROOT / "reports" / f"validation_{VALIDATION_YEAR}.json"
TOLERANCE_M = 0.25      # one wave-height bin of the analysis (windows.HS_BIN_M)
HIGH_WAVES_M = 1.75
N_BOOT = 1000


def _limits(table: pd.DataFrame, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """Limits fitted on `n_boot` resamples of the days."""
    x = table["hs_work_mean"].to_numpy(float)
    out = table["vessels"].to_numpy(float)
    possible = table["fleet_size_month"].to_numpy(float)
    limits = []
    for _ in range(n_boot):
        i = rng.integers(0, len(x), len(x))
        _, b0, b1 = windows._fit_curve(x[i], out[i], possible[i])
        limits.append(-b0 / b1 if b1 < 0 else np.nan)
    return np.array(limits)


def verdict(limit: float, published: float, difference_ci: tuple[float, float]) -> str:
    """confirmed, contradicted or inconclusive, by the rule in the module docstring."""
    same = difference_ci[0] <= 0 <= difference_ci[1]
    close = abs(limit - published) <= TOLERANCE_M
    if same and close:
        return "confirmed"
    if not same and not close:
        return "contradicted"
    return "inconclusive"


def compare_limits(new: pd.DataFrame, old: pd.DataFrame, published: float, n_boot: int = N_BOOT,
                   seed: int = 0) -> dict:
    """The limit of the validation days against the limit of the same calendar months of the analysis year."""
    months = set(pd.to_datetime(new["date"]).dt.month)
    old = old[pd.to_datetime(old["date"]).dt.month.isin(months)]
    rng = np.random.default_rng(seed)
    fits, boots = [], []
    for t in (new, old):
        fits.append(windows.fit_threshold(t, n_boot=0))
        boots.append(_limits(t, n_boot, rng))
    difference = boots[0] - boots[1]
    ci = [float(v) for v in np.nanpercentile(difference, [2.5, 97.5])]

    def part(fit, boot):
        return {"hs50_m": round(fit["x50"], 2), "ci95_m": [round(float(v), 2) for v in np.nanpercentile(boot, [2.5, 97.5])],
                "ceiling": round(fit["ceiling"], 3), "intercept": round(fit["intercept"], 4),
                "slope": round(fit["slope"], 4), "n_days": fit["n_days"], "n_vessel_days": fit["n_vessel_days"]}

    return {"validation": part(fits[0], boots[0]), "same_months_analysis_year": part(fits[1], boots[1]),
            "published_hs50_m": published, "difference_m": round(fits[0]["x50"] - fits[1]["x50"], 2),
            "difference_ci95_m": [round(v, 2) for v in ci], "tolerance_m": TOLERANCE_M,
            "verdict": verdict(fits[0]["x50"], published, (ci[0], ci[1]))}


def predict_days(new: pd.DataFrame, published_fit: dict) -> dict:
    """The unchanged published curve and 'same as yesterday' on the validation days."""
    t = forecast.add_features(new).dropna(subset=["share_out_yesterday"])
    shares = {forecast.YESTERDAY: t["share_out_yesterday"].to_numpy(float),
              forecast.WAVE_CURVE: windows.share_out_probability(published_fit, t["hs_work_mean"].to_numpy(float))}
    fleet = t["fleet_size_month"].to_numpy(float)
    return {"n_days": int(len(t)),
            "mean_vessels_out": round(float(t["vessels"].mean()), 2),
            "mean_vessels_predicted": round(float((shares[forecast.WAVE_CURVE] * fleet).mean()), 2),
            "models": [{"name": name, **forecast.scores(t, share)} for name, share in shares.items()]}


def high_waves(new: pd.DataFrame, limit: float = HIGH_WAVES_M) -> dict:
    t = new[new["hs_work_mean"] >= limit]
    return {"above_m": limit, "days": int(len(t)), "vessel_days_out": int(t["vessels"].sum()),
            "vessel_days_possible": int(t["fleet_size_month"].sum())}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Test the 2025 wave limit on 2024.")
    parser.add_argument("--area", default="horns-rev")
    args = parser.parse_args(argv)

    report = json.loads(windows.REPORT_JSON.read_text(encoding="utf-8"))
    weather_daily = windows.daily_weather(windows.area_hourly(args.area), tuple(report["work_hours_utc"]))
    _, new_csv = visits.output_paths(args.area, VALIDATION_YEAR)
    new = windows.activity_table(pd.read_csv(new_csv), weather_daily, args.area)
    old = windows.activity_table(pd.read_csv(windows.VISITS_CSV), weather_daily, args.area)
    if new.empty:
        parser.error(f"no published CTV days in {new_csv.name}")

    months = sorted(pd.to_datetime(new["date"]).dt.strftime("%Y-%m").unique())
    result = {"area": args.area, "year": VALIDATION_YEAR, "months": months,
              "fleet_size_month": [int(new["fleet_size_month"].min()), int(new["fleet_size_month"].max())],
              "limit": compare_limits(new, old, report["hs50_m"]),
              "days": predict_days(new, report["fits"]["hs_work_mean"]),
              "high_waves": high_waves(new),
              "by_wave": windows.share_by_bin(new, args.area).drop(columns=["area", "vessel_class"]).to_dict("records")}
    REPORT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"-> {REPORT_JSON.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
