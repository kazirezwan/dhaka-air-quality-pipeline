"""Turn an API payload into tidy hourly rows."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from pipeline.config import POLLUTANTS


def to_frame(payload: dict, city: str, ingested_at: datetime, now_local: datetime) -> pd.DataFrame:
    h = payload["hourly"]
    df = pd.DataFrame({"ts": pd.to_datetime(h["time"]), **{p: pd.to_numeric(pd.Series(h[p]), errors="coerce") for p in POLLUTANTS}})
    df.insert(0, "city", city)
    df = df[df["ts"] <= pd.Timestamp(now_local).floor("h")]          # drop forecast hours
    df = df.dropna(subset=POLLUTANTS, how="all")                        # hours the model has not produced yet
    df[POLLUTANTS] = df[POLLUTANTS].astype("float64").round(2)
    df["ingested_at"] = pd.Timestamp(ingested_at).tz_localize(None) if pd.Timestamp(ingested_at).tzinfo else pd.Timestamp(ingested_at)
    return df.reset_index(drop=True)
