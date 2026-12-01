# Bangladesh air-quality pipeline

[![Pipeline + Pages](https://github.com/kazirezwan/dhaka-air-quality-pipeline/actions/workflows/pipeline.yml/badge.svg)](https://github.com/kazirezwan/dhaka-air-quality-pipeline/actions/workflows/pipeline.yml)

**Live dashboard:** https://kazirezwan.github.io/dhaka-air-quality-pipeline/ · refreshed daily at 08:17 Dhaka time

A small but complete production-style batch pipeline. Every day GitHub Actions pulls hourly PM2.5, PM10,
NO₂, SO₂, O₃, CO and US AQI for Bangladesh's eight divisional cities, validates the payload against a data
contract, upserts it into a partitioned Parquet store, builds analytics marts with DuckDB, and publishes a
dashboard plus machine-readable JSON to GitHub Pages.

```
Open-Meteo API ──► extract (retries + backoff) ──► contract checks ──► hourly rows
     8 cities                                         (fail closed)          │
                                                                              ▼
 GitHub Pages ◄── publish JSON + meta.json ◄── DuckDB marts ◄── Parquet store (date= partitions,
   dashboard                                                     idempotent upsert, `data` branch)
```

## Design decisions

| Concern | How it's handled |
|---|---|
| **Backfill vs incremental** | the first run backfills the API maximum (92 days); later runs fetch a 3-day overlap window |
| **Late corrections** | the model revises recent hours, so rows are **upserted** on `(city, ts)`; only changed rows get a new `ingested_at` |
| **Idempotency** | rerunning with the same data changes nothing; unchanged partitions are not rewritten, so git history only grows with real data |
| **Atomic writes** | partitions are written to a staging directory and swapped in |
| **Data contract** | units, variables, array lengths, timestamp format, duplicate hours, UTC offset and plausibility bounds; any violation fails the run, and the previous dashboard stays live |
| **State between runs** | the Parquet store lives on the `data` branch: restored before the run, committed after it |
| **Forecast leakage** | hours after the run time are dropped, as are hours the model has not produced yet |
| **Transient failures** | HTTP 429/5xx and network errors retry with exponential backoff |
| **Consumers** | `data/meta.json` publishes schema, row counts, freshness and run stats; [data-quality-observatory](https://github.com/kazirezwan/data-quality-observatory) monitors it |

## Marts

- `daily`: city × day means, max AQI, hour coverage and a completeness flag (≥ 18 h)
- `latest`: last-24-hour means and current AQI category per city
- `ranking`: 7-day mean PM2.5
- `diurnal`: average PM2.5 by hour of day
- `exceedance`: share of complete days above the WHO 2021 24-hour guideline (15 μg/m³)

## Tests

`pytest` (15 tests, offline fixtures): contract violations (6 cases), forecast/empty-hour filtering, AQI
categories, idempotent upsert with a revised value, no staging leftovers, marts, retry and give-up
behaviour, and an end-to-end run that is executed twice to prove nothing changes on the second run.
CI runs the tests before every live run.

```bash
pip install -r requirements.txt
pytest -q
python -m pipeline.run --store /tmp/store --site /tmp/site --fixtures tests/fixtures --now 2026-12-01T18:30:00+00:00
python -m pipeline.run --store store --site _site          # live
```

## Data caveat

Open-Meteo serves the CAMS global atmospheric composition model (~40 km grid). These are modelled
estimates, useful for trends and comparisons between cities, not a substitute for ground monitors.
Data: Open-Meteo (CC BY 4.0) / Copernicus Atmosphere Monitoring Service.

MIT licence.
