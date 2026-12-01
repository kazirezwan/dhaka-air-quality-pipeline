"""Data contract for the Open-Meteo hourly air-quality payload. Violations stop the pipeline."""
from __future__ import annotations

import re

from pipeline.config import BOUNDS, EXPECTED_UNITS, POLLUTANTS

TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


class ContractError(ValueError):
    pass


def validate(payload: dict, city: str) -> None:
    errors = []
    hourly, units = payload.get("hourly"), payload.get("hourly_units", {})
    if not isinstance(hourly, dict) or "time" not in hourly:
        raise ContractError(f"{city}: payload has no hourly.time")
    n = len(hourly["time"])
    if n == 0:
        errors.append("no hourly rows")
    if payload.get("utc_offset_seconds") != 6 * 3600:
        errors.append(f"unexpected utc_offset_seconds={payload.get('utc_offset_seconds')}")
    bad_times = [t for t in hourly["time"] if not TIME_RE.match(t)]
    if bad_times:
        errors.append(f"{len(bad_times)} malformed timestamps, e.g. {bad_times[0]!r}")
    if len(set(hourly["time"])) != n:
        errors.append("duplicate timestamps")
    for p in POLLUTANTS:
        if p not in hourly:
            errors.append(f"missing variable {p}")
            continue
        if len(hourly[p]) != n:
            errors.append(f"{p}: {len(hourly[p])} values for {n} timestamps")
        if units.get(p) != EXPECTED_UNITS[p]:
            errors.append(f"{p}: unit {units.get(p)!r} != {EXPECTED_UNITS[p]!r}")
        lo, hi = BOUNDS[p]
        out = [v for v in hourly[p] if v is not None and not lo <= v <= hi]
        if out:
            errors.append(f"{p}: {len(out)} values outside [{lo}, {hi}], e.g. {out[0]}")
    if errors:
        raise ContractError(f"{city}: " + "; ".join(errors))
