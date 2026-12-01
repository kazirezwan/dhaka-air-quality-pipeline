"""Hive-partitioned Parquet store with idempotent upserts.

Model values for recent hours get revised on later runs, so the newest ingestion of a (city, ts)
row wins. Re-running a load with the same data leaves the store byte-for-byte equivalent in content.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pandas as pd

TABLE = "air_quality"
KEY = ["city", "ts"]


def partition_dir(store: Path, date: str) -> Path:
    return store / TABLE / f"date={date}"


def upsert(store: Path, rows: pd.DataFrame) -> dict:
    """Merge rows into daily partitions. Returns counts of inserted/updated/unchanged rows."""
    stats = {"inserted": 0, "updated": 0, "unchanged": 0, "partitions": 0}
    if rows.empty:
        return stats
    con = duckdb.connect()
    rows = rows.copy()
    rows["date"] = rows["ts"].dt.strftime("%Y-%m-%d")
    value_cols = [c for c in rows.columns if c not in KEY + ["date", "ingested_at"]]
    for date, new in rows.groupby("date"):
        target = partition_dir(store, date)
        new = new.drop(columns="date")
        con.register("new", new)
        if (target / "data.parquet").exists():
            con.execute(f"create or replace table old as select * from read_parquet('{target / 'data.parquet'}', hive_partitioning = false)")
            cmp = " or ".join(f"o.{c} is distinct from n.{c}" for c in value_cols)
            stats["inserted"] += con.execute("select count(*) from new n anti join old o using (city, ts)").fetchall()[0][0]
            stats["updated"] += con.execute(f"select count(*) from new n join old o using (city, ts) where {cmp}").fetchall()[0][0]
            stats["unchanged"] += con.execute(f"select count(*) from new n join old o using (city, ts) where not ({cmp})").fetchall()[0][0]
            # rows that are new or whose values changed replace the old version; unchanged rows keep
            # their original ingested_at so it only moves on real revisions
            con.execute(f"create or replace table changed as select n.* from new n left join old o using (city, ts) where o.city is null or ({cmp})")
            if con.execute("select count(*) from changed").fetchall()[0][0] == 0:
                con.unregister("new")
                continue  # nothing new in this partition: leave the file untouched (no git churn)
            merged = "select o.* from old o anti join changed c using (city, ts) union all select * from changed"
        else:
            stats["inserted"] += len(new)
            merged = "select * from new"
        # write to a staging dir outside the table, then swap in: readers never see a half-written partition
        tmp = store / "_staging" / target.name
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir(parents=True)
        con.execute(f"copy ({merged} order by city, ts) to '{tmp / 'data.parquet'}' (format parquet, compression zstd)")
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.rename(target)
        con.unregister("new")
        stats["partitions"] += 1
    staging = store / "_staging"
    if staging.exists() and not any(staging.iterdir()):
        staging.rmdir()
    return stats


def read_all(store: Path) -> str:
    """SQL table expression over the whole store (empty-safe)."""
    files = list((store / TABLE).glob("date=*/data.parquet"))
    if not files:
        raise FileNotFoundError("store is empty")
    return f"read_parquet('{store / TABLE}/date=*/data.parquet', hive_partitioning = true)"
