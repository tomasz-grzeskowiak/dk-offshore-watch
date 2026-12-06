"""Offline tests of the weather download and the monthly store: fake Open-Meteo answers."""

from datetime import date

import pandas as pd
import pytest

from dkoffshore import store, weather

FARM = pd.Series({"farm_id": "horns-rev-i", "centre_lat": 55.48614, "centre_lon": 7.84055})


def fake_payload(url, params, cell=(55.458, 7.875)):
    """Hourly answer shaped like Open-Meteo's, for the requested days and variables."""
    hours = pd.date_range(params["start_date"], pd.Timestamp(params["end_date"]) + pd.Timedelta(hours=23), freq="h")
    hourly = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in hours]}
    for i, name in enumerate(params["hourly"].split(",")):
        hourly[name] = [round(1 + i + h / 100, 2) for h in range(len(hours))]
    return {"latitude": cell[0], "longitude": cell[1], "utc_offset_seconds": 0, "hourly": hourly}


class FakeApi:
    def __init__(self):
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, params))
        return fake_payload(url, params)


def test_request_params_pin_model_use_sea_cells_and_inclusive_end():
    p = weather.request_params(weather.WIND, 55.5, 7.8, date(2023, 1, 1), date(2024, 1, 1))
    assert p["start_date"] == "2023-01-01" and p["end_date"] == "2023-12-31"
    assert p["models"] == "ecmwf_ifs" and p["cell_selection"] == "sea" and p["timezone"] == "GMT"
    assert p["wind_speed_unit"] == "ms"
    assert p["hourly"] == "wind_speed_10m,wind_speed_100m,wind_direction_10m,wind_gusts_10m"
    assert weather.request_params(weather.WAVES, 55.5, 7.8, date(2023, 1, 1), date(2023, 2, 1))["models"] == "meteofrance_wave"


def test_response_to_frame_renames_and_keeps_gaps():
    payload = {"utc_offset_seconds": 0, "hourly": {
        "time": ["2023-01-01T00:00", "2023-01-01T01:00"],
        "wave_height": [1.5, None], "wave_period": [6, 6.1],
        "wave_direction": [270, 271], "wind_wave_height": [1, 1], "swell_wave_height": [0.5, 0.5]}}
    df = weather.response_to_frame(payload, weather.WAVES)
    assert list(df.columns) == ["time_utc"] + list(weather.WAVES.variables.values())
    assert df["time_utc"].iloc[1] == pd.Timestamp("2023-01-01 01:00", tz="UTC")
    assert df["wave_height_m"].iloc[0] == 1.5 and pd.isna(df["wave_height_m"].iloc[1])


def test_response_must_be_utc():
    with pytest.raises(ValueError, match="UTC"):
        weather.response_to_frame({"utc_offset_seconds": 3600, "hourly": {"time": []}}, weather.WIND)


def test_fetch_farm_joins_waves_and_wind_and_reports_grid_cells():
    fake = FakeApi()
    df, cells = weather.fetch_farm(FARM, date(2023, 1, 1), date(2023, 1, 3), get_json=fake)
    assert [url for url, _ in fake.calls] == [weather.WAVES.url, weather.WIND.url]
    assert list(df.columns) == weather.COLUMNS
    assert len(df) == 48 and df.notna().all().all()
    assert [c["source"] for c in cells] == ["waves", "wind"]
    assert cells[0]["distance_km"] == pytest.approx(3.6, abs=0.3)


def test_year_windows():
    assert list(weather.year_windows(date(2022, 6, 1), date(2024, 2, 1))) == [
        (date(2022, 6, 1), date(2023, 1, 1)),
        (date(2023, 1, 1), date(2024, 1, 1)),
        (date(2024, 1, 1), date(2024, 2, 1)),
    ]


def test_update_writes_monthly_files_and_grid_cells(tmp_path):
    farms = pd.DataFrame([FARM, FARM.copy().replace({"horns-rev-i": "anholt"})])
    fake = FakeApi()
    hours = weather.update(farms, date(2023, 12, 31), date(2024, 1, 2), get_json=fake,
                           weather_dir=tmp_path, log=lambda m: None)
    assert hours == 2 * 48
    assert len(fake.calls) == 2 * 2 * 2                    # farms x year windows x sources
    assert sorted(p.name for p in (tmp_path / "horns-rev-i").glob("*.csv")) == ["2023-12.csv", "2024-01.csv"]
    cells = pd.read_csv(tmp_path / "grid_cells.csv")
    assert list(cells.columns) == weather.GRID_COLUMNS and len(cells) == 4

    df = weather.load("anholt", weather_dir=tmp_path)
    assert len(df) == 48 and str(df["time_utc"].dt.tz) == "UTC"


def test_store_merges_and_replaces_rows(tmp_path):
    t = pd.to_datetime(["2023-01-31 23:00", "2023-02-01 00:00"], utc=True)
    store.save(pd.DataFrame({"time_utc": t, "x": [1.0, 2.0]}), tmp_path)
    store.save(pd.DataFrame({"time_utc": t[:1], "x": [9.0]}), tmp_path)
    df = store.load(tmp_path)
    assert df["x"].tolist() == [9.0, 2.0]
    assert store.load(tmp_path, start="2023-02-01")["x"].tolist() == [2.0]
    assert (tmp_path / "2023-01.csv").read_text().splitlines()[1] == "2023-01-31T23:00Z,9.00"
