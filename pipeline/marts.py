"""Analytics marts computed with DuckDB over the Parquet store."""
from __future__ import annotations

from pathlib import Path

import duckdb

from pipeline.config import WHO_24H, aqi_category
from pipeline.store import read_all


def build_marts(store: Path) -> dict:
    con = duckdb.connect()
    con.execute(f"create view aq as select * exclude (date) from {read_all(store)}")
    q = lambda sql: con.execute(sql).df()  # noqa: E731

    con.execute("""
        create table daily as
        select city, cast(ts as date) as day,
               round(avg(pm2_5), 1) as pm2_5, round(avg(pm10), 1) as pm10,
               round(avg(nitrogen_dioxide), 1) as no2, max(us_aqi) as max_aqi,
               count(*) as hours, count(*) >= 18 as complete
        from aq group by all order by city, day""")
    daily = q("select * from daily order by city, day")

    latest = q("""
        with last_ts as (select city, max(ts) as ts from aq group by city)
        select a.city, l.ts as latest_hour,
               round(avg(a.pm2_5), 1) as pm2_5_24h, round(avg(a.pm10), 1) as pm10_24h,
               max(a.us_aqi) as max_aqi_24h,
               arg_max(a.us_aqi, a.ts) as aqi_now
        from aq a join last_ts l using (city)
        where a.ts > l.ts - interval 24 hour
        group by all order by pm2_5_24h desc""")
    latest["category"] = [aqi_category(v) for v in latest["aqi_now"]]

    ranking = q("""
        with recent as (select * from daily where complete and day > (select max(day) from daily where complete) - interval 7 day)
        select city, round(avg(pm2_5), 1) as pm2_5_7d, count(*) as days from recent group by city order by pm2_5_7d desc""")

    diurnal = q("""
        select hour(ts) as hour, round(avg(pm2_5) filter (where city = 'Dhaka'), 1) as dhaka,
               round(avg(pm2_5), 1) as all_cities
        from aq where ts > (select max(ts) from aq) - interval 30 day group by hour order by hour""")

    who = WHO_24H["pm2_5"]
    exceed = q(f"""
        select city, count(*) as complete_days,
               count(*) filter (where pm2_5 > {who}) as days_over_who,
               round(100.0 * count(*) filter (where pm2_5 > {who}) / count(*), 1) as pct_over_who,
               round(max(pm2_5), 1) as worst_day_pm2_5
        from daily where complete group by city order by pct_over_who desc, city""")

    overall = con.execute("select count(*), min(ts), max(ts), count(distinct city), count(distinct cast(ts as date)) from aq").fetchall()[0]
    schema = [{"name": r[0], "type": r[1]} for r in con.execute("describe aq").fetchall()]
    return {"daily": daily, "latest": latest, "ranking": ranking, "diurnal": diurnal, "exceedance": exceed,
            "overall": {"rows": overall[0], "first_hour": str(overall[1]), "last_hour": str(overall[2]),
                        "cities": overall[3], "days": overall[4]}, "schema": schema}
