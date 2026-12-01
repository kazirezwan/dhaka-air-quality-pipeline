"""Write the static site: HTML/JS from site/ plus JSON data products and a meta.json contract."""
from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from pipeline.config import WHO_24H

SITE_SRC = Path(__file__).resolve().parents[1] / "site"


def records(df):
    return json.loads(df.to_json(orient="records", date_format="iso"))


def publish(marts: dict, out: Path, run_stats: dict) -> Path:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE_SRC, out)
    data = out / "data"
    data.mkdir(exist_ok=True)
    payload = {
        "daily": records(marts["daily"]),
        "latest": records(marts["latest"]),
        "ranking": records(marts["ranking"]),
        "diurnal": records(marts["diurnal"]),
        "exceedance": records(marts["exceedance"]),
    }
    for name, rows in payload.items():
        (data / f"{name}.json").write_text(json.dumps(rows))
    meta = {
        "dataset": "bangladesh_air_quality_hourly",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": "Open-Meteo Air Quality API (CAMS global model), https://open-meteo.com/",
        "grain": "one row per city per hour (Asia/Dhaka local time)",
        "who_24h_guideline_ugm3": WHO_24H,
        "overall": marts["overall"],
        "row_counts": {k: len(v) for k, v in payload.items()},
        "schema": marts["schema"],
        "last_run": run_stats,
    }
    (data / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    return out
