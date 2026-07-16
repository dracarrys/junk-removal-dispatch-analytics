"""
Clean & join raw dispatch extracts into analytics-ready tables (Pandas).

Reads:   data/raw/jobs_raw.csv, gps_logs.csv, trucks.csv
Writes:  data/processed/{fact_jobs,dim_truck,dim_location,dim_datetime}.csv

Responsibilities:
  * type coercion, dedup, and validity filtering on raw jobs
  * derive per-job metrics: completion minutes, on-time flag, actual inter-job
    drive time (from GPS), and idle minutes (engine on, speed ~0)
  * attach the optimal drive time between consecutive stops (distance backend)
  * shape everything into star-schema-ready frames
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

from distance import optimal_drive_minutes, backend

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "processed")


def _load_raw():
    jobs = pd.read_csv(os.path.join(RAW, "jobs_raw.csv"))
    gps = pd.read_csv(os.path.join(RAW, "gps_logs.csv"))
    trucks = pd.read_csv(os.path.join(RAW, "trucks.csv"))
    return jobs, gps, trucks


def _clean_jobs(jobs: pd.DataFrame) -> pd.DataFrame:
    ts_cols = [
        "requested_at", "window_start", "window_end",
        "depart_time", "arrival_time", "completion_time",
    ]
    for c in ts_cols:
        jobs[c] = pd.to_datetime(jobs[c], errors="coerce")

    before = len(jobs)
    jobs = jobs.drop_duplicates(subset="job_id")
    # keep only completed jobs with a valid arrival/completion ordering
    jobs = jobs[jobs["status"] == "completed"].copy()
    jobs = jobs[jobs["completion_time"] > jobs["arrival_time"]]
    dropped = before - len(jobs)
    print(f"  cleaned jobs: kept {len(jobs):,}, dropped {dropped:,} "
          f"(cancelled / duplicate / invalid)")

    jobs["completion_minutes"] = (
        jobs["completion_time"] - jobs["arrival_time"]
    ).dt.total_seconds() / 60.0

    # on-time = arrived within the promised window (+15 min grace)
    grace = pd.Timedelta(minutes=15)
    jobs["on_time"] = (
        (jobs["arrival_time"] >= jobs["window_start"])
        & (jobs["arrival_time"] <= jobs["window_end"] + grace)
    )
    jobs["minutes_late"] = np.where(
        jobs["arrival_time"] > jobs["window_end"],
        (jobs["arrival_time"] - jobs["window_end"]).dt.total_seconds() / 60.0,
        0.0,
    )
    return jobs.sort_values(["truck_id", "arrival_time"]).reset_index(drop=True)


def _gps_idle_minutes(gps: pd.DataFrame) -> pd.DataFrame:
    """Idle minutes per truck per day = stationary pings (speed<2) x 5 min interval."""
    gps["ping_time"] = pd.to_datetime(gps["ping_time"], errors="coerce")
    gps["date"] = gps["ping_time"].dt.date
    gps["is_idle"] = gps["speed_mph"] < 2.0
    idle = (
        gps.groupby(["truck_id", "date"])["is_idle"].sum().mul(5).reset_index()
        .rename(columns={"is_idle": "idle_minutes"})
    )
    return idle


def _add_route_metrics(jobs: pd.DataFrame) -> pd.DataFrame:
    """Per job, compute actual drive time (from the GPS-derived depart->arrival
    span) and the optimal drive time for the same leg (routing engine)."""
    jobs = jobs.copy()
    jobs["date"] = jobs["arrival_time"].dt.date

    # Actual inter-job drive = time the truck spent moving from its previous
    # stop to this pickup (excludes on-site work and loading buffers).
    jobs["actual_drive_min"] = (
        jobs["arrival_time"] - jobs["depart_time"]
    ).dt.total_seconds() / 60.0

    # Optimal drive for the same origin->destination leg. The leg origin
    # (prev_lat/prev_lng) is carried on each raw row by the dispatch export.
    jobs["optimal_drive_min"] = jobs.apply(
        lambda r: optimal_drive_minutes(
            r["prev_lat"], r["prev_lng"], r["pickup_lat"], r["pickup_lng"]
        ),
        axis=1,
    )
    jobs["actual_drive_min"] = jobs["actual_drive_min"].clip(lower=0)
    return jobs


def build_dimensions(jobs: pd.DataFrame, trucks: pd.DataFrame):
    # dim_truck
    dim_truck = trucks.rename(columns={"capacity_cy": "capacity_cy"})[
        ["truck_id", "driver", "capacity_cy"]
    ].copy()

    # dim_location: unique pickup points + the depot dropoff
    locs = jobs[["pickup_address", "pickup_lat", "pickup_lng", "service_zone"]].copy()
    locs = locs.rename(columns={
        "pickup_address": "address", "pickup_lat": "lat",
        "pickup_lng": "lng", "service_zone": "service_zone",
    }).drop_duplicates(subset=["address"]).reset_index(drop=True)
    depot = jobs[["dropoff_address", "dropoff_lat", "dropoff_lng"]].iloc[0]
    depot_row = pd.DataFrame([{
        "address": depot["dropoff_address"], "lat": depot["dropoff_lat"],
        "lng": depot["dropoff_lng"], "service_zone": "Depot",
    }])
    dim_location = pd.concat([locs, depot_row], ignore_index=True)
    dim_location.insert(0, "location_id", range(1, len(dim_location) + 1))

    # dim_datetime: one row per calendar date present in the data
    dates = pd.to_datetime(sorted(jobs["arrival_time"].dt.date.unique()))
    dim_datetime = pd.DataFrame({
        "date_id": [int(d.strftime("%Y%m%d")) for d in dates],
        "date": [d.date().isoformat() for d in dates],
        "day_of_week": [d.day_name() for d in dates],
        "is_weekend": [d.weekday() >= 5 for d in dates],
        "week_of_year": [int(d.strftime("%V")) for d in dates],
        "month": [d.month for d in dates],
    })
    return dim_truck, dim_location, dim_datetime


def build_fact(jobs: pd.DataFrame, dim_location: pd.DataFrame, idle: pd.DataFrame):
    addr_to_id = dict(zip(dim_location["address"], dim_location["location_id"]))
    depot_id = dim_location.loc[dim_location["service_zone"] == "Depot", "location_id"].iloc[0]

    fact = pd.DataFrame({
        "job_id": jobs["job_id"],
        "truck_id": jobs["truck_id"],
        "pickup_location_id": jobs["pickup_address"].map(addr_to_id),
        "dropoff_location_id": depot_id,
        "date_id": jobs["arrival_time"].dt.strftime("%Y%m%d").astype(int),
        "job_hour": jobs["arrival_time"].dt.hour,
        "requested_at": jobs["requested_at"],
        "window_start": jobs["window_start"],
        "window_end": jobs["window_end"],
        "arrival_time": jobs["arrival_time"],
        "completion_time": jobs["completion_time"],
        "completion_minutes": jobs["completion_minutes"].round(1),
        "on_time": jobs["on_time"].astype(int),
        "minutes_late": jobs["minutes_late"].round(1),
        "actual_drive_min": jobs["actual_drive_min"].round(1),
        "optimal_drive_min": jobs["optimal_drive_min"].round(1),
        "load_size_cy": jobs["load_size_cy"],
        "load_size_label": jobs["load_size_label"],
        "price_usd": jobs["price_usd"],
        "service_zone": jobs["service_zone"],
    })
    return fact


def main():
    os.makedirs(OUT, exist_ok=True)
    print(f"Distance backend: {backend()}")
    jobs, gps, trucks = _load_raw()
    jobs = _clean_jobs(jobs)
    jobs = _add_route_metrics(jobs)
    idle = _gps_idle_minutes(gps)

    dim_truck, dim_location, dim_datetime = build_dimensions(jobs, trucks)
    fact = build_fact(jobs, dim_location, idle)

    fact.to_csv(os.path.join(OUT, "fact_jobs.csv"), index=False)
    dim_truck.to_csv(os.path.join(OUT, "dim_truck.csv"), index=False)
    dim_location.to_csv(os.path.join(OUT, "dim_location.csv"), index=False)
    dim_datetime.to_csv(os.path.join(OUT, "dim_datetime.csv"), index=False)
    idle.to_csv(os.path.join(OUT, "truck_idle_daily.csv"), index=False)

    print(f"  fact_jobs: {len(fact):,} rows")
    print(f"  dim_truck: {len(dim_truck)}  dim_location: {len(dim_location)}  "
          f"dim_datetime: {len(dim_datetime)}")
    print(f"  -> {os.path.normpath(OUT)}")


if __name__ == "__main__":
    main()
