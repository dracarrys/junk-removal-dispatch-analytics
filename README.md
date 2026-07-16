# Junk Removal & Hauling Dispatch Analytics — Route & Fleet Optimization Pipeline

A data analytics project that analyzes job dispatch, routing, and fleet
utilization data for a junk-removal and hauling service. It transforms raw job
and GPS data into an analytics-ready star schema used to identify scheduling
inefficiencies and reduce drive time between jobs.

> **Runs end-to-end with one command and zero external services.** The SQL model
> is executed in SQLite (the DDL is PostgreSQL-compatible), and drive-time
> estimation falls back to an offline haversine engine when no Google Maps API
> key is present — so `python run_pipeline.py` produces the full results below on
> a clean checkout.

## Architecture

```
Raw job/dispatch data (CSV)
        │   truck GPS logs + completion timestamps
        ▼
Python cleaning & joins (Pandas)      src/clean_transform.py
        ▼
SQL data model — star schema          sql/schema.sql  →  outputs/dispatch.db
        ▼
SQL analytics (utilization,           sql/analytics/*.sql
 idle time, route efficiency)
        ▼
Power BI dashboard  /  charts         docs/powerbi_model.md + outputs/charts/
```

- **Ingest** — Job requests, truck GPS logs, and completion timestamps exported from the dispatch system (`src/generate_data.py` produces a realistic synthetic extract).
- **Transform** — Python (Pandas) cleans and joins job, driver, and location data.
- **Model** — SQL builds a fact/dimension structure for jobs, trucks, routes, and time.
- **Analyze** — SQL queries calculate utilization, idle time, and route efficiency metrics.
- **Visualize** — Power BI dashboard for daily operations and management review (model spec in [`docs/powerbi_model.md`](docs/powerbi_model.md); matplotlib charts reproduce the key visuals for CLI review).

## Tech Stack

| Layer            | Tool                                             |
|------------------|--------------------------------------------------|
| Data Processing  | Python (Pandas, NumPy)                           |
| Database         | SQL — PostgreSQL-compatible DDL, run on SQLite   |
| Visualization    | Power BI (+ matplotlib for headless charts)      |
| Distance/Mapping | Google Maps Distance Matrix API (haversine fallback) |

## Data Model

The raw dispatch data is organized into a star schema:

| Table          | Description                                                        |
|----------------|-------------------------------------------------------------------|
| `fact_jobs`    | Job ID, truck ID, pickup/dropoff time, drive time, load size, price |
| `dim_truck`    | Truck ID, driver, capacity                                        |
| `dim_location` | Pickup/dropoff address, latitude/longitude, service zone         |
| `dim_datetime` | Job date, hour, day of week                                      |

## Quick Start

```bash
pip install -r requirements.txt
python run_pipeline.py            # generate → clean → model → analyze
# optional: use the real routing API
export GOOGLE_MAPS_API_KEY=...    # Windows: set GOOGLE_MAPS_API_KEY=...
python run_pipeline.py --days 30 --seed 42
```

Outputs land in `outputs/`: `dispatch.db` (the SQL model), `metrics/*.csv`
(one per analytics query), `charts/*.png`, and `findings.md`.

## Analytics Highlights

- Daily truck utilization rate
- Average job completion time by service zone
- Missed or delayed pickup windows
- Route efficiency: actual vs. optimal drive time between jobs

## Key Findings

_Results below are reproduced verbatim from a run over 30 days of dispatch data
(792 jobs, 6 trucks); regenerate with `python run_pipeline.py`._

- **Route efficiency:** ~**16%** of inter-job drive time (≈3,200 of 19,700 minutes) is recoverable by sequencing stops optimally instead of in request order — an estimated **~15% reduction in average drive time between jobs**.
- **Fleet utilization:** **2 of 6 trucks (T05, T06) run below 50% daily utilization**, a clear opportunity to rebalance job assignments across the fleet.
- **Pickup windows:** ~**5%** of jobs missed their promised pickup window, concentrated in the busiest zones (Central) and in later-in-day jobs as schedule drift accumulates.
- **Completion time:** on-site work averages ~**47 min/job**, fairly even across zones.

### Dashboard visuals

| Truck utilization | Route efficiency | Completion by zone |
|---|---|---|
| ![Utilization](outputs/charts/truck_utilization.png) | ![Route efficiency](outputs/charts/route_efficiency.png) | ![Zone completion](outputs/charts/zone_completion_time.png) |

## Route & Fleet Optimization Notes

- **Drive time** is measured per leg as the GPS `depart → arrival` span; the
  **optimal** comparison is the routing engine's best-case drive time for the
  same origin/destination pair (Google Maps Distance Matrix, or offline
  haversine). The gap between them is the recoverable opportunity.
- **Utilization** = productive minutes (inter-job drive + on-site work) over an
  8-hour scheduled shift, averaged across each truck's active days.
- **Idle time** is derived from GPS pings where engine speed ≈ 0
  (`data/processed/truck_idle_daily.csv`).

## Repository Layout

```
├── run_pipeline.py            # one-command orchestrator (ingest→transform→model→analyze)
├── requirements.txt
├── src/
│   ├── generate_data.py       # synthetic raw dispatch extract
│   ├── clean_transform.py     # Pandas cleaning & joins → star-schema frames
│   ├── distance.py            # Google Maps Distance Matrix / haversine fallback
│   ├── load_model.py          # build SQL star schema (SQLite) & load
│   └── analytics.py           # run analytics SQL, export metrics + charts
├── sql/
│   ├── schema.sql             # star-schema DDL (PostgreSQL-compatible)
│   └── analytics/             # utilization / zone / missed-windows / route-efficiency
├── docs/powerbi_model.md      # Power BI model, DAX measures, report spec
├── data/{raw,processed}/      # generated raw extracts & cleaned tables
└── outputs/                   # dispatch.db, metrics/, charts/, findings.md
```

## Dataset

Dispatch data modeled after typical junk-removal and hauling operations: job
requests, truck assignments, completion times, and pickup/dropoff locations.
Fully synthetic — no real customers, addresses, or PII.

## Author

**Gkeri Pepelasi** — [github.com/dracarrys](https://github.com/dracarrys)
