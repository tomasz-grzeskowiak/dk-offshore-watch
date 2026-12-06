"""Weather windows: at what wave height do crew transfer vessels stop going out?

Inputs are the published daily counts (data/aggregates/visits_daily.csv) and the hourly
weather per farm (data/weather/). Nothing here needs MMSI numbers, except the working
hours, which are read from the local visits table when it exists.

1. **Working hours.** CTVs make day trips. The window used for the daily weather is
   computed from the visits: from the 10th percentile of the hour the first visit of a
   vessel-day starts to the 90th percentile of the hour the last one ends (UTC).
2. **Daily weather of an area.** Hourly weather averaged over the area's farms, then the
   mean and the maximum of the significant wave height (Hs) and the mean wind speed over
   the working hours.
3. **Share of the fleet out.** For each day: CTVs with a visit / CTVs seen in the area in
   that month (`fleet_size_month`).
4. **Threshold from the data.** A logistic curve of the share out against the daytime
   mean Hs, fitted by maximum likelihood with one observation per vessel and day. The
   curve has a ceiling, the share out in calm weather, because there is not always work
   for the whole fleet. `hs50` is the wave height where the share falls to half of that
   ceiling. A bootstrap over days gives a 95 % interval. The fit is repeated per season.
5. **Comparison with a public limit.** Petersen et al. (2026), arXiv:2602.08787, use
   limits on Hs "from common crew transfer vessels (CTVs) to large service operation
   vessels (SOVs)", 1.5 m for the CTV end of the range.
6. **Workable days per farm.** For all farms and 2022-2025, the share of days in each
   calendar month with a daytime mean Hs below the data threshold and below 1.5 m.

Command line:

    python -m dkoffshore.windows --area horns-rev

Output: data/aggregates/ctv_activity_by_wave_height.csv, data/aggregates/workable_days_monthly.csv,
reports/weather_windows.json and two figures in reports/figures/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

from dkoffshore import ais, weather
from dkoffshore.privacy import assert_no_identifiers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
AGG_DIR = DATA_DIR / "aggregates"
REPORTS_DIR = ROOT / "reports"
VISITS_CSV = AGG_DIR / "visits_daily.csv"
BY_WAVE_CSV = AGG_DIR / "ctv_activity_by_wave_height.csv"
WORKABLE_CSV = AGG_DIR / "workable_days_monthly.csv"
REPORT_JSON = REPORTS_DIR / "weather_windows.json"

DEFAULT_WORK_HOURS_UTC = (5, 15)        # used when there is no local visits table
PUBLIC_CTV_LIMIT_M = 1.5
PUBLIC_SOURCE = ("Petersen et al. (2026), Hs* from 1.5 m (CTV) to 4.5 m (large SOV), "
                 "https://arxiv.org/abs/2602.08787")
HS_BIN_M = 0.25
N_BOOT = 1000
WINDOW_YEARS = (2022, 2025)
# Fjord sites: the wave model cell is out at sea, not where the turbines stand.
UNRELIABLE_WAVES = {"ronland", "nissum-bredning"}

BY_WAVE_COLUMNS = ["area", "vessel_class", "hs_from_m", "hs_to_m", "days", "vessel_days_out",
                   "vessel_days_possible", "share_out"]
WORKABLE_COLUMNS = ["farm_id", "month", "threshold", "threshold_m", "days", "workable_days", "share",
                    "share_min_year", "share_max_year", "wave_data_reliable"]


# --- working hours -------------------------------------------------------------

def work_hours(visits: pd.DataFrame, vessel_class: str = "CTV", low: float = 0.1, high: float = 0.9) -> tuple[int, int]:
    """(first hour, last hour) of the working day in UTC, from the visits of one class."""
    v = visits[visits["vessel_class"] == vessel_class].copy()
    if v.empty:
        return DEFAULT_WORK_HOURS_UTC
    v["date"] = v["start_utc"].dt.date
    days = v.groupby(["mmsi", "date"]).agg(first=("start_utc", "min"), last=("end_utc", "max"))
    first = days["first"].dt.hour + days["first"].dt.minute / 60
    last = days["last"].dt.hour + days["last"].dt.minute / 60
    return int(np.floor(first.quantile(low))), int(np.ceil(last.quantile(high)))


# --- daily weather -------------------------------------------------------------

def daily_weather(hourly: pd.DataFrame, hours: tuple[int, int]) -> pd.DataFrame:
    """Daily statistics over the working hours [first, last) of an hourly weather table."""
    t = pd.to_datetime(hourly["time_utc"], utc=True)
    day = hourly[(t.dt.hour >= hours[0]) & (t.dt.hour < hours[1])].copy()
    day["date"] = t[day.index].dt.date
    out = day.groupby("date").agg(hs_work_mean=("wave_height_m", "mean"),
                                  hs_work_max=("wave_height_m", "max"),
                                  wind_work_mean=("wind_speed_10m_ms", "mean"))
    return out.reset_index()


def area_hourly(area: str, start=None, end=None, load=weather.load) -> pd.DataFrame:
    """Hourly weather averaged over the farms of an area."""
    frames = [load(f, start, end) for f in ais.AREAS[area]]
    hourly = pd.concat(frames).groupby("time_utc", as_index=False).mean(numeric_only=True)
    return hourly


# --- activity and threshold ----------------------------------------------------

def activity_table(visits_daily: pd.DataFrame, weather_daily: pd.DataFrame, area: str,
                   vessel_class: str = "CTV") -> pd.DataFrame:
    """Published daily counts of one class joined to the daily weather."""
    v = visits_daily[(visits_daily["area"] == area) & (visits_daily["vessel_class"] == vessel_class)].copy()
    v["date"] = pd.to_datetime(v["date"]).dt.date
    t = v.merge(weather_daily, on="date", how="inner")
    t["share_out"] = t["vessels"] / t["fleet_size_month"]
    return t.dropna(subset=["hs_work_mean"]).reset_index(drop=True)


def _fit_curve(x: np.ndarray, out: np.ndarray, possible: np.ndarray) -> tuple[float, float, float]:
    """Ceiling, intercept and slope of share = ceiling / (1 + exp(-(intercept + slope * x))).

    Fitted by maximum likelihood on grouped counts (vessels out of possible). The ceiling is
    the share out in calm weather: below 1 when there is less work, for example in winter.
    It keeps the amount of work apart from the wave limit.
    """
    def nll(params):
        q = expit(params[0]) * expit(params[1] + params[2] * x)
        q = np.clip(q, 1e-9, 1 - 1e-9)
        return -np.sum(out * np.log(q) + (possible - out) * np.log(1 - q))

    start = [2.0, 3.0 * np.median(x), -3.0]
    res = minimize(nll, start, method="L-BFGS-B", bounds=[(-5, 10), (-50, 50), (-30, 0)])
    return float(expit(res.x[0])), float(res.x[1]), float(res.x[2])


def fit_threshold(table: pd.DataFrame, x: str = "hs_work_mean", n_boot: int = N_BOOT, seed: int = 0) -> dict:
    """Wave height where the share out falls to half of its calm-weather level, with a bootstrap interval over days."""
    xv = table[x].to_numpy(float)
    out = table["vessels"].to_numpy(float)
    possible = table["fleet_size_month"].to_numpy(float)
    ceiling, b0, b1 = _fit_curve(xv, out, possible)
    rng = np.random.default_rng(seed)
    boot = []
    for _ in range(n_boot):
        i = rng.integers(0, len(xv), len(xv))
        _, c0, c1 = _fit_curve(xv[i], out[i], possible[i])
        if c1 < 0:
            boot.append(-c0 / c1)
    low, high = np.percentile(boot, [2.5, 97.5]) if boot else (np.nan, np.nan)
    q = np.clip(ceiling * expit(b0 + b1 * xv), 1e-9, 1 - 1e-9)
    deviance = -2 * np.sum(out * np.log(q) + (possible - out) * np.log(1 - q))
    return {"variable": x, "ceiling": ceiling, "intercept": b0, "slope": b1, "x50": -b0 / b1,
            "x50_ci95": [float(low), float(high)], "n_days": int(len(xv)),
            "n_vessel_days": int(possible.sum()), "deviance": float(deviance), "n_boot": n_boot}


SEASONS = {"Winter (Dec-Feb)": (12, 1, 2), "Spring (Mar-May)": (3, 4, 5),
           "Summer (Jun-Aug)": (6, 7, 8), "Autumn (Sep-Nov)": (9, 10, 11)}


def fit_by_season(table: pd.DataFrame, min_days: int = 30, n_boot: int = 200) -> dict:
    """The wave limit fitted separately for each season with enough days."""
    months = pd.to_datetime(table["date"]).dt.month
    out = {}
    for name, season in SEASONS.items():
        part = table[months.isin(season)]
        if len(part) >= min_days and part["vessels"].sum() > 0:
            f = fit_threshold(part, n_boot=n_boot)
            out[name] = {"hs50_m": round(f["x50"], 2), "ci95_m": [round(v, 2) for v in f["x50_ci95"]],
                         "n_days": f["n_days"], "ceiling": round(f["ceiling"], 3)}
    return out


def share_out_probability(fit: dict, hs: np.ndarray) -> np.ndarray:
    return fit.get("ceiling", 1.0) * expit(fit["intercept"] + fit["slope"] * np.asarray(hs))


def share_by_bin(table: pd.DataFrame, area: str, vessel_class: str = "CTV", bin_m: float = HS_BIN_M) -> pd.DataFrame:
    """Share of the fleet out per daytime-mean Hs bin, over all days."""
    t = table.copy()
    t["hs_from_m"] = np.floor(t["hs_work_mean"] / bin_m) * bin_m
    g = t.groupby("hs_from_m").agg(days=("date", "size"), vessel_days_out=("vessels", "sum"),
                                   vessel_days_possible=("fleet_size_month", "sum")).reset_index()
    g["hs_to_m"] = g["hs_from_m"] + bin_m
    g["share_out"] = (g["vessel_days_out"] / g["vessel_days_possible"]).round(3)
    g["area"], g["vessel_class"] = area, vessel_class
    return g[BY_WAVE_COLUMNS]


# --- workable days -------------------------------------------------------------

def workable_days_monthly(daily_by_farm: dict[str, pd.DataFrame], thresholds: dict[str, float]) -> pd.DataFrame:
    """Share of days per farm and calendar month with daytime mean Hs below each threshold."""
    rows = []
    for farm_id, daily in daily_by_farm.items():
        d = daily.dropna(subset=["hs_work_mean"]).copy()
        d["month"] = pd.to_datetime(d["date"]).dt.month
        d["year"] = pd.to_datetime(d["date"]).dt.year
        for name, limit in thresholds.items():
            d["ok"] = d["hs_work_mean"] < limit
            per_year = d.groupby(["month", "year"])["ok"].mean()
            for month, g in d.groupby("month"):
                years = per_year.loc[month]
                rows.append({"farm_id": farm_id, "month": int(month), "threshold": name,
                             "threshold_m": round(limit, 2), "days": len(g), "workable_days": int(g["ok"].sum()),
                             "share": round(g["ok"].mean(), 3), "share_min_year": round(years.min(), 3),
                             "share_max_year": round(years.max(), 3),
                             "wave_data_reliable": farm_id not in UNRELIABLE_WAVES})
    return pd.DataFrame(rows, columns=WORKABLE_COLUMNS)


# --- figures -------------------------------------------------------------------

# Reference palette of the dataviz method (light mode).
SERIES = ["#257de0", "#f47230", "#00b894"]
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def figure_share_vs_wave(by_bin: pd.DataFrame, fit: dict, path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    _style(ax)
    centre = by_bin["hs_from_m"] + HS_BIN_M / 2
    size = 30 + 12 * by_bin["days"]
    ax.scatter(centre, by_bin["share_out"], s=size, color=SERIES[0], edgecolor="white", linewidth=1.5,
               zorder=3, label="Observed (dot area = number of days)")
    xs = np.linspace(0, max(4.0, by_bin["hs_to_m"].max()), 200)
    ax.plot(xs, share_out_probability(fit, xs), color=SERIES[1], linewidth=2, zorder=2,
            label="Fitted curve")
    for x in (fit["x50"], PUBLIC_CTV_LIMIT_M):
        ax.axvline(x, color=TEXT_2, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
    ax.text(fit["x50"] + 0.05, 1.08, f"Limit from the data\n{fit['x50']:.2f} m", color=TEXT, fontsize=9,
            va="bottom", ha="left" if fit["x50"] >= PUBLIC_CTV_LIMIT_M else "right")
    ax.text(PUBLIC_CTV_LIMIT_M - 0.05, 1.08, f"Public CTV limit\n{PUBLIC_CTV_LIMIT_M} m", color=TEXT_2, fontsize=9,
            va="bottom", ha="right" if fit["x50"] >= PUBLIC_CTV_LIMIT_M else "left")
    ax.set_xlim(0, xs.max())
    ax.set_ylim(-0.03, 1.06)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Significant wave height, daytime mean (m)", color=TEXT_2, fontsize=9)
    ax.set_ylabel("Share of the CTV fleet out", color=TEXT_2, fontsize=9)
    fig.suptitle(title, x=0.01, ha="left", color=TEXT, fontsize=12, y=1.0)
    ax.legend(frameon=False, fontsize=9, labelcolor=TEXT, loc="upper right", bbox_to_anchor=(1, 0.93))
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def figure_workable_days(workable: pd.DataFrame, names: dict[str, str], threshold: str, path: Path,
                         title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    w = workable[(workable["threshold"] == threshold) & workable["wave_data_reliable"]]
    grid = w.pivot(index="farm_id", columns="month", values="share")
    grid = grid.loc[grid.mean(axis=1).sort_values().index]
    cmap = LinearSegmentedColormap.from_list("seq_blue", SEQ_BLUE)
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(grid) + 1.4), dpi=150)
    ax.imshow(grid.to_numpy(), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for (i, j), value in np.ndenumerate(grid.to_numpy()):
        ax.text(j, i, f"{value * 100:.0f}", ha="center", va="center", fontsize=7,
                color="white" if value > 0.55 else TEXT)
    ax.set_xticks(range(12), ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_yticks(range(len(grid)), [names.get(f, f) for f in grid.index])
    ax.tick_params(length=0, colors=TEXT_2, labelsize=8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, 12), minor=True)
    ax.set_yticks(np.arange(-0.5, len(grid)), minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="minor", length=0)
    fig.suptitle(title, x=0.01, ha="left", color=TEXT, fontsize=11)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --- main ----------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Weather windows from vessel activity and wave height.")
    parser.add_argument("--area", choices=sorted(ais.AREAS), default="horns-rev")
    args = parser.parse_args(argv)

    visits_path = DATA_DIR / "raw" / "visits" / f"{args.area}.parquet"
    hours = work_hours(pd.read_parquet(visits_path)) if visits_path.exists() else DEFAULT_WORK_HOURS_UTC

    visits_daily = pd.read_csv(VISITS_CSV)
    weather_daily = daily_weather(area_hourly(args.area), hours)
    table = activity_table(visits_daily, weather_daily, args.area)
    if table.empty:
        parser.error(f"no published CTV days for {args.area}")
    fits = {x: fit_threshold(table, x) for x in ("hs_work_mean", "hs_work_max", "wind_work_mean")}
    fit = fits["hs_work_mean"]
    by_season = fit_by_season(table)

    by_bin = share_by_bin(table, args.area)
    farms = pd.read_csv(DATA_DIR / "farms.csv")
    start, end = f"{WINDOW_YEARS[0]}-01-01", f"{WINDOW_YEARS[1] + 1}-01-01"
    daily_by_farm = {f: daily_weather(weather.load(f, start, end), hours) for f in farms["farm_id"]}
    workable = workable_days_monthly(daily_by_farm, {"data": fit["x50"], "public": PUBLIC_CTV_LIMIT_M})

    for name, df in [("ctv_activity_by_wave_height", by_bin), ("workable_days_monthly", workable)]:
        assert_no_identifiers(df.columns, name)
    AGG_DIR.mkdir(parents=True, exist_ok=True)
    by_bin.to_csv(BY_WAVE_CSV, index=False, lineterminator="\n")
    workable.to_csv(WORKABLE_CSV, index=False, lineterminator="\n")

    months = sorted(pd.to_datetime(table["date"]).dt.strftime("%Y-%m").unique())
    reliable = workable[(workable["threshold"] == "data") & workable["wave_data_reliable"]]
    report = {
        "area": args.area, "farms": ais.AREAS[args.area], "vessel_class": "CTV",
        "months": months, "work_hours_utc": list(hours),
        "correlation_vessels_vs": {x: round(float(table["share_out"].corr(table[x])), 3)
                                   for x in ("hs_work_mean", "hs_work_max", "wind_work_mean")},
        "fits": {k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items()}
                 for k, v in fits.items()},
        "hs50_by_season": by_season,
        "hs50_m": round(fit["x50"], 2), "hs50_ci95_m": [round(v, 2) for v in fit["x50_ci95"]],
        "public_ctv_limit_m": PUBLIC_CTV_LIMIT_M, "public_source": PUBLIC_SOURCE,
        "share_out_at_public_limit": round(float(share_out_probability(fit, PUBLIC_CTV_LIMIT_M)), 3),
        "workable_share_data_threshold": {
            "best_month": reliable.groupby("month")["share"].mean().idxmax().item(),
            "worst_month": reliable.groupby("month")["share"].mean().idxmin().item(),
            "mean_by_farm": reliable.groupby("farm_id")["share"].mean().round(3).sort_values().to_dict(),
        },
        "unreliable_wave_farms": sorted(UNRELIABLE_WAVES),
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    names = dict(zip(farms["farm_id"], farms["name"]))
    period = f"{months[0]} to {months[-1]}" if len(months) > 1 else months[0]
    figure_share_vs_wave(by_bin, fit, REPORTS_DIR / "figures" / "ctv_share_vs_wave_height.png",
                         f"Horns Rev I-III: crew transfer vessels out vs. wave height ({period})")
    figure_workable_days(workable, names, "data", REPORTS_DIR / "figures" / "workable_days_by_month.png",
                         f"Days with daytime mean wave height below {fit['x50']:.2f} m, "
                         f"% of days, {WINDOW_YEARS[0]}-{WINDOW_YEARS[1]}")
    print(f"{args.area}: {len(table)} days ({period}), working hours {hours[0]:02d}-{hours[1]:02d} UTC, "
          f"CTV wave limit (share out halves) {fit['x50']:.2f} m, calm-weather share {fit['ceiling']:.0%} "
          f"(95% CI {fit['x50_ci95'][0]:.2f}-{fit['x50_ci95'][1]:.2f}), "
          f"public limit {PUBLIC_CTV_LIMIT_M} m -> {REPORT_JSON.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
