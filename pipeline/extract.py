"""HTTP extraction with retries and exponential backoff."""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from pipeline.config import API_URL, POLLUTANTS, TIMEZONE, USER_AGENT


def get_json(url: str, params: dict, attempts: int = 5, base_delay: float = 2.0, session=None) -> dict:
    session = session or requests.Session()
    last = None
    for i in range(attempts):
        try:
            r = session.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:  # ValueError: invalid JSON
            last = e
            if i < attempts - 1:
                time.sleep(base_delay * 2**i)
    raise RuntimeError(f"giving up on {url} after {attempts} attempts: {last}")


def fetch_city(lat: float, lon: float, past_days: int, **kw) -> dict:
    params = {
        "latitude": lat, "longitude": lon, "hourly": ",".join(POLLUTANTS),
        "timezone": TIMEZONE, "past_days": past_days, "forecast_days": 1,
    }
    return get_json(API_URL, params, **kw)


def load_fixture(fixtures: Path, city: str) -> dict:
    return json.loads((fixtures / f"{city.lower()}.json").read_text())
