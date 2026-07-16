# Power BI Dashboard — Model & Report Spec

The pipeline outputs a star schema (in `outputs/dispatch.db` and as CSVs in
`data/processed/`) that loads directly into Power BI. Because a `.pbix` cannot
render in a headless/CLI environment, the matplotlib charts in `outputs/charts/`
reproduce the report's key visuals, and this document specifies the Power BI
build so it can be reproduced in Power BI Desktop.

## 1. Get Data

Either source works — they contain the same rows:

- **PostgreSQL**: load the four tables after running `sql/schema.sql` and the
  loader against Postgres.
- **CSV** (fastest to demo): `Get Data → Text/CSV` for each file in
  `data/processed/`: `fact_jobs`, `dim_truck`, `dim_location`, `dim_datetime`.

## 2. Model relationships (star schema)

| From (many)              | To (one)                    | Cardinality |
|--------------------------|-----------------------------|-------------|
| `fact_jobs[truck_id]`    | `dim_truck[truck_id]`       | *:1         |
| `fact_jobs[pickup_location_id]` | `dim_location[location_id]` | *:1  |
| `fact_jobs[date_id]`     | `dim_datetime[date_id]`     | *:1         |

Mark `dim_datetime` as the date table (`date` column).

## 3. DAX measures

```DAX
Total Jobs            = COUNTROWS(fact_jobs)
Total Revenue         = SUM(fact_jobs[price_usd])
Avg Completion (min)  = AVERAGE(fact_jobs[completion_minutes])
On-Time %             = DIVIDE(SUM(fact_jobs[on_time]), COUNTROWS(fact_jobs))

Actual Drive (min)    = SUM(fact_jobs[actual_drive_min])
Optimal Drive (min)   = SUM(fact_jobs[optimal_drive_min])
Recoverable Drive %   =
    DIVIDE([Actual Drive (min)] - [Optimal Drive (min)], [Actual Drive (min)])

-- Utilization: busy minutes vs. an 8h (480 min) shift, averaged over active days
Busy Minutes          = SUM(fact_jobs[completion_minutes]) + SUM(fact_jobs[actual_drive_min])
Active Days           = DISTINCTCOUNT(fact_jobs[date_id])
Utilization Rate      = DIVIDE([Busy Minutes], [Active Days] * 480)
```

## 4. Report pages

**Page 1 — Daily Operations**
- KPI cards: Total Jobs, On-Time %, Avg Completion (min), Total Revenue
- Bar: Utilization Rate by `dim_truck[truck_id]` (conditional format < 0.50 red)
- Line: Total Jobs by `dim_datetime[date]`
- Map: `dim_location` pickup points colored by `service_zone`

**Page 2 — Route & Fleet Optimization (management review)**
- Clustered bar: Actual vs. Optimal Drive (min) — headline recoverable %
- Matrix: `service_zone` × Avg Completion, Missed %, Total Revenue
- Table: under-utilized trucks (Utilization Rate < 0.50)
- Slicers: date range, service zone, truck

## 5. Refresh

Re-run `python run_pipeline.py`, then **Refresh** in Power BI to pull the
regenerated `data/processed/` CSVs (or reconnect to Postgres).
