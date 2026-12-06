"""Offline tests of the AIS step on a tiny zip shaped like DMA's daily files."""

import zipfile
from datetime import date

import pandas as pd
import pytest

from dkoffshore import ais

HEADER = ("# Timestamp,Type of mobile,MMSI,Latitude,Longitude,Navigational status,ROT,SOG,COG,Heading,IMO,"
          "Callsign,Name,Ship type,Cargo type,Width,Length,Type of position fixing device,Draught,Destination,"
          "ETA,Data source type,A,B,C,D")


def row(ts, mobile, mmsi, lat, lon, sog="10.5", length="27", name="SOME NAME"):
    return (f"{ts},{mobile},{mmsi},{lat},{lon},Under way using engine,0.0,{sog},90.0,91,1234567,OXAB2,{name},"
            f"Other,,9,{length},GPS,2.1,ESBJERG,05/09/2025 06:00:00,AIS,10,17,4,5")


BBOX = ais.BBox(min_lon=7.5, min_lat=55.4, max_lon=7.9, max_lat=55.8)


@pytest.fixture
def day_zip(tmp_path):
    lines = [
        HEADER,
        row("01/09/2025 06:00:00", "Class A", 219000001, 55.50, 7.80),              # inside
        row("01/09/2025 06:00:10", "Class A", 219000001, 55.51, 7.81, sog="Unknown"),  # inside, bad SOG
        row("01/09/2025 07:30:00", "Class B", 219000002, 55.70, 7.60, length=""),   # inside, class B
        row("01/09/2025 06:00:00", "Class A", 219000003, 56.50, 7.80),              # north of the box
        row("01/09/2025 06:00:00", "Class A", 219000004, 55.50, 8.20),              # east of the box
        row("01/09/2025 06:00:00", "Base Station", 2190064, 55.60, 7.70),           # not a ship
        row("01/09/2025 06:00:00", "AtoN", 992191000, 55.60, 7.70),                 # aid to navigation
        row("01/09/2025 08:00:00", "Class A", 219000005, 55.60, 7.70).replace("ESBJERG", '"SKAGEN,DK::"'),
        row("01/09/2025 08:00:00", "Class A", 219000006, 55.60, 7.70).replace("ESBJERG", "SKAGEN,DK"),
    ]
    path = tmp_path / "aisdk-2025-09-01.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("aisdk-2025-09-01.csv", "\n".join(lines) + "\n")
    return path


def test_filter_zip_keeps_ships_in_the_box_and_drops_identity_columns(day_zip, tmp_path):
    out = tmp_path / "out" / "2025-09-01.parquet"
    messages = []
    assert ais.filter_zip(day_zip, BBOX, out, tmp_dir=tmp_path, log=messages.append) == 4
    assert messages == ["  aisdk-2025-09-01.zip: skipped 1 malformed lines"]   # the unquoted comma
    df = pd.read_parquet(out)
    assert df["mmsi"].tolist() == [219000001, 219000001, 219000002, 219000005]   # quoted comma is fine
    assert df["time_utc"].iloc[0] == pd.Timestamp("2025-09-01 06:00:00")
    assert df["sog_kn"].iloc[0] == 10.5 and pd.isna(df["sog_kn"].iloc[1])
    assert df["length_m"].iloc[0] == 27 and pd.isna(df["length_m"].iloc[2])
    assert df["time_utc"].iloc[3] == pd.Timestamp("2025-09-01 08:00:00")
    for column in ("name", "callsign", "imo", "destination", "eta"):
        assert column not in df.columns
    assert not list(tmp_path.glob("**/*.csv"))          # the unpacked CSV is gone


def test_process_day_downloads_filters_deletes_zip_and_skips_when_done(day_zip, tmp_path):
    ais_dir = tmp_path / "ais"
    calls = []

    def fake_download(url, path):
        calls.append(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(day_zip.read_bytes())
        return path

    kwargs = dict(ais_dir=ais_dir, download_file=fake_download, log=lambda m: None)
    assert ais.process_day(date(2025, 9, 1), "aisdk-2025-09-01.zip", "horns-rev", BBOX, **kwargs) == 4
    assert calls == [f"{ais.BUCKET_URL}/aisdk-2025-09-01.zip"]
    assert not (ais_dir / "zips" / "aisdk-2025-09-01.zip").exists()
    assert ais.process_day(date(2025, 9, 1), "aisdk-2025-09-01.zip", "horns-rev", BBOX, **kwargs) is None
    assert len(calls) == 1

    df = ais.load("horns-rev", ais_dir=ais_dir)
    assert len(df) == 4 and str(df["time_utc"].dt.tz) == "UTC"


def test_area_bbox_covers_all_farms_with_margin():
    farms = pd.DataFrame({
        "farm_id": ["horns-rev-i", "horns-rev-ii", "horns-rev-iii", "anholt"],
        "bbox_min_lon": [7.80, 7.55, 7.55, 11.1], "bbox_min_lat": [55.47, 55.56, 55.63, 56.5],
        "bbox_max_lon": [7.88, 7.63, 7.77, 11.3], "bbox_max_lat": [55.50, 55.65, 55.74, 56.7],
    })
    box = ais.area_bbox("horns-rev", farms, margin=0.02)
    assert box == ais.BBox(pytest.approx(7.53), pytest.approx(55.45), pytest.approx(7.90), pytest.approx(55.76))


class FakeListing:
    def __init__(self, pages):
        self.pages = list(pages)
        self.params = []

    def __call__(self, url, params=None, timeout=None):
        self.params.append(params)
        text = self.pages.pop(0)

        class Resp:
            def raise_for_status(self):
                pass

        resp = Resp()
        resp.text = text
        return resp


def test_list_daily_files_follows_pages_and_skips_monthly_files():
    page1 = ("<ListBucketResult><IsTruncated>true</IsTruncated>"
             "<Contents><Key>2023/aisdk-2023-01.zip</Key><Size>15000000000</Size></Contents>"
             "<Contents><Key>2024/aisdk-2024-09-01.zip</Key><Size>800</Size></Contents>"
             "<NextContinuationToken>abc</NextContinuationToken></ListBucketResult>")
    page2 = ("<ListBucketResult><IsTruncated>false</IsTruncated>"
             "<Contents><Key>aisdk-2025-09-01.zip</Key><Size>700</Size></Contents>"
             "<Contents><Key>!_README_information_CSV_files.txt</Key><Size>5</Size></Contents></ListBucketResult>")
    fake = FakeListing([page1, page2])
    files = ais.list_daily_files(get=fake)
    assert files == {date(2024, 9, 1): ("2024/aisdk-2024-09-01.zip", 800),
                     date(2025, 9, 1): ("aisdk-2025-09-01.zip", 700)}
    assert fake.params[1]["continuation-token"] == "abc"
