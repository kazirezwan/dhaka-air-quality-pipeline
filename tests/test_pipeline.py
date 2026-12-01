import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest
import requests

from pipeline import extract
from pipeline.config import CITIES, aqi_category
from pipeline.contract import ContractError, validate
from pipeline.marts import build_marts
from pipeline.run import run
from pipeline.store import TABLE, upsert
from pipeline.transform import to_frame

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 1, 18, 30, tzinfo=UTC)  # = 2026-12-02 00:30 in Dhaka


def payload(city="dhaka"):
    return json.loads((FIX / f"{city}.json").read_text())


def frame(p=None, ingested=datetime(2026, 12, 1, 18, 30)):
    return to_frame(p or payload(), "Dhaka", ingested, datetime(2026, 12, 2, 0, 30))


# ---------------- contract ----------------
def test_fixture_satisfies_contract():
    for city in CITIES:
        validate(payload(city.lower()), city)


@pytest.mark.parametrize("mutate, message", [
    (lambda p: p["hourly"].pop("pm2_5"), "missing variable pm2_5"),
    (lambda p: p["hourly_units"].__setitem__("pm10", "mg/m³"), "unit"),
    (lambda p: p["hourly"]["pm2_5"].__setitem__(0, -3.0), "outside"),
    (lambda p: p["hourly"]["time"].__setitem__(1, p["hourly"]["time"][0]), "duplicate timestamps"),
    (lambda p: p["hourly"]["ozone"].pop(), "values for"),
    (lambda p: p.__setitem__("utc_offset_seconds", 0), "utc_offset"),
])
def test_contract_violations_are_reported(mutate, message):
    p = copy.deepcopy(payload())
    mutate(p)
    with pytest.raises(ContractError, match=message):
        validate(p, "Dhaka")


# ---------------- transform ----------------
def test_forecast_and_empty_hours_are_dropped():
    df = frame()
    assert df["ts"].max() <= pd.Timestamp("2026-12-02 00:00")
    sylhet = to_frame(payload("sylhet"), "Sylhet", datetime(2026, 12, 1), datetime(2026, 12, 2, 0, 30))
    assert sylhet["pm2_5"].notna().all()  # trailing null model hours removed
    assert len(sylhet) < len(df)


def test_aqi_categories():
    assert [aqi_category(v) for v in (10, 50, 51, 151, 301, None)] == ["Good", "Good", "Moderate", "Unhealthy", "Hazardous", None]


# ---------------- store ----------------
def test_upsert_is_idempotent_and_applies_revisions(tmp_path):
    first = upsert(tmp_path, frame())
    assert first["inserted"] == len(frame()) and first["updated"] == 0
    again = upsert(tmp_path, frame(ingested=datetime(2026, 12, 2, 6, 0)))
    assert again == {"inserted": 0, "updated": 0, "unchanged": len(frame()), "partitions": 0}
    revised = payload()
    revised["hourly"]["pm2_5"][-40] = 999.0  # a model revision of one recent hour
    r = upsert(tmp_path, frame(revised, ingested=datetime(2026, 12, 2, 7, 0)))
    assert r["updated"] == 1 and r["inserted"] == 0
    import duckdb
    rows = duckdb.sql(f"select count(*), count(*) filter (where pm2_5 = 999), max(ingested_at) from read_parquet('{tmp_path / TABLE}/*/data.parquet', hive_partitioning = false)").fetchall()[0]
    assert rows[0] == len(frame()) and rows[1] == 1
    assert str(rows[2]) == "2026-12-02 07:00:00"  # only the revised row moved its ingested_at


def test_no_staging_leftovers(tmp_path):
    upsert(tmp_path, frame())
    assert not (tmp_path / "_staging").exists()
    assert all(p.name.startswith("date=") for p in (tmp_path / TABLE).iterdir())


# ---------------- marts + end to end ----------------
def test_end_to_end_with_fixtures(tmp_path):
    stats = run(tmp_path / "store", tmp_path / "site", fixtures=FIX, now=NOW)
    assert stats["backfill"] is True and stats["overall"]["cities"] == 8
    site = tmp_path / "site"
    assert (site / "index.html").exists()
    meta = json.loads((site / "data" / "meta.json").read_text())
    assert meta["dataset"] == "bangladesh_air_quality_hourly" and meta["row_counts"]["latest"] == 8
    latest = json.loads((site / "data" / "latest.json").read_text())
    assert latest[0]["city"] == "Dhaka"  # fixture makes Dhaka the most polluted
    assert all(r["category"] for r in latest)
    # second run: nothing new
    stats2 = run(tmp_path / "store", tmp_path / "site", fixtures=FIX, now=NOW)
    assert stats2["inserted"] == 0 and stats2["updated"] == 0 and stats2["backfill"] is False


def test_marts_values(tmp_path):
    upsert(tmp_path, frame())
    m = build_marts(tmp_path)
    daily = m["daily"]
    assert (daily["hours"] <= 24).all()
    assert m["exceedance"].iloc[0]["pct_over_who"] == 100.0  # every Dhaka day in the fixture is above 15 μg/m³
    assert list(m["diurnal"]["hour"]) == list(range(24))


# ---------------- extraction ----------------
class FakeResp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), 0

    def get(self, *a, **k):
        self.calls += 1
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_retries_then_succeeds():
    s = FakeSession([requests.ConnectionError("boom"), FakeResp(503), FakeResp(200, {"ok": 1})])
    assert extract.get_json("u", {}, attempts=3, base_delay=0, session=s) == {"ok": 1}
    assert s.calls == 3


def test_gives_up_after_attempts():
    s = FakeSession([FakeResp(429)] * 3)
    with pytest.raises(RuntimeError, match="giving up"):
        extract.get_json("u", {}, attempts=3, base_delay=0, session=s)
