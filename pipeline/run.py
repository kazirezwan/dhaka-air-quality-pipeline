"""Entry point: extract -> validate -> transform -> upsert -> marts -> publish.

python -m pipeline.run --store store --site _site               # live
python -m pipeline.run --store store --site _site --fixtures tests/fixtures   # offline
"""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from pipeline.config import CITIES, MAX_PAST_DAYS
from pipeline.contract import validate
from pipeline.extract import fetch_city, load_fixture
from pipeline.marts import build_marts
from pipeline.publish import publish
from pipeline.store import TABLE, upsert

DHAKA = timezone(timedelta(hours=6))


def run(store: Path, site: Path, fixtures: Path | None = None, past_days: int | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    first_run = not any((store / TABLE).glob("date=*"))
    days = past_days or (MAX_PAST_DAYS if first_run else 3)  # backfill once, then a small overlap window
    frames = []
    from pipeline.transform import to_frame
    for city, (lat, lon) in CITIES.items():
        payload = load_fixture(fixtures, city) if fixtures else fetch_city(lat, lon, days)
        validate(payload, city)
        frames.append(to_frame(payload, city, ingested_at=now.replace(tzinfo=None), now_local=now.astimezone(DHAKA).replace(tzinfo=None)))
    rows = pd.concat(frames, ignore_index=True)
    stats = upsert(store, rows)
    stats.update({"fetched_rows": len(rows), "past_days": days, "backfill": first_run, "run_at": now.isoformat(timespec="seconds")})
    marts = build_marts(store)
    publish(marts, site, stats)
    return {**stats, "overall": marts["overall"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store")
    ap.add_argument("--site", default="_site")
    ap.add_argument("--fixtures", default=None)
    ap.add_argument("--past-days", type=int, default=None)
    ap.add_argument("--now", default=None, help="ISO time override (for fixtures)")
    a = ap.parse_args()
    now = datetime.fromisoformat(a.now) if a.now else None
    print(json.dumps(run(Path(a.store), Path(a.site), Path(a.fixtures) if a.fixtures else None, a.past_days, now), indent=1, default=str))
