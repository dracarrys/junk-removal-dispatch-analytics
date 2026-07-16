"""
Synthetic dispatch data generator.

Produces raw CSV extracts that mimic what a junk-removal & hauling dispatch
system would export:

    data/raw/jobs_raw.csv      - one row per job request / assignment / completion
    data/raw/trucks.csv        - fleet reference (source for dim_truck)
    data/raw/gps_logs.csv      - periodic truck GPS pings (source of idle/drive time)

The generator intentionally bakes in realistic operational problems so the
downstream analytics can surface them:
  * a couple of trucks are chronically under-assigned (< 50% utilization)
  * routing is greedy-by-request-time, not distance-optimal, leaving slack
    that route optimization can recover (~15% of inter-job drive time)
  * some jobs miss their promised pickup window

Data is fully synthetic. No real customers, addresses, or PII.
"""

from __future__ import annotations

import argparse
import math
import os
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from distance import optimal_drive_minutes

RAW_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "raw")

# --- Service area: a fictional metro laid out around a depot -----------------
DEPOT = ("Depot / Transfer Station", 39.7392, -104.9903)  # depot & dropoff facility

SERVICE_ZONES = {
    "North":   (39.82, -104.98, 0.05),
    "South":   (39.65, -104.99, 0.05),
    "East":    (39.74, -104.88, 0.05),
    "West":    (39.74, -105.10, 0.05),
    "Central": (39.74, -104.99, 0.03),
}

STREET_NAMES = [
    "Maple", "Oak", "Cedar", "Birch", "Pine", "Elm", "Walnut", "Chestnut",
    "Aspen", "Willow", "Juniper", "Spruce", "Hickory", "Poplar", "Sycamore",
]
STREET_TYPES = ["St", "Ave", "Blvd", "Ln", "Dr", "Ct", "Way"]

# --- Fleet -------------------------------------------------------------------
# capacity is in cubic yards. Two trucks (T05, T06) are deliberately kept
# lightly loaded to create an under-utilization signal in the data.
TRUCKS = [
    {"truck_id": "T01", "driver": "A. Rivera",   "capacity_cy": 20, "target_jobs": 7},
    {"truck_id": "T02", "driver": "B. Okafor",    "capacity_cy": 20, "target_jobs": 7},
    {"truck_id": "T03", "driver": "C. Nguyen",    "capacity_cy": 15, "target_jobs": 6},
    {"truck_id": "T04", "driver": "D. Alvarez",   "capacity_cy": 15, "target_jobs": 6},
    {"truck_id": "T05", "driver": "E. Johansson", "capacity_cy": 12, "target_jobs": 3},  # under-used
    {"truck_id": "T06", "driver": "F. Haddad",    "capacity_cy": 12, "target_jobs": 2},  # under-used
]

LOAD_SIZES = {  # label -> (cubic yards, base price USD)
    "1/8 truck": (2.5, 129),
    "1/4 truck": (5.0, 219),
    "1/2 truck": (10.0, 379),
    "3/4 truck": (15.0, 499),
    "Full truck": (20.0, 629),
}


def haversine_miles(lat1, lon1, lat2, lon2):
    R = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def random_address(rng: random.Random, zone: str):
    lat0, lon0, spread = SERVICE_ZONES[zone]
    lat = lat0 + rng.uniform(-spread, spread)
    lon = lon0 + rng.uniform(-spread, spread)
    num = rng.randint(100, 9999)
    addr = f"{num} {rng.choice(STREET_NAMES)} {rng.choice(STREET_TYPES)}"
    return addr, round(lat, 6), round(lon, 6)


def generate(days: int, seed: int):
    rng = random.Random(seed)
    np.random.seed(seed)

    jobs = []
    gps = []
    job_counter = 0
    start_date = datetime(2025, 6, 2)  # a Monday

    for d in range(days):
        day = start_date + timedelta(days=d)
        if day.weekday() == 6:  # closed Sundays
            continue

        for truck in TRUCKS:
            # jobs per truck per day varies around its target (creates the
            # utilization spread between well-used and under-used trucks)
            n_jobs = max(0, int(round(np.random.normal(truck["target_jobs"], 1.0))))
            if n_jobs == 0:
                continue

            # Two clocks per crew, both starting at the depot at 08:00:
            #   planned_clock -> the schedule promised to customers, built on
            #                    OPTIMAL routing (well-sequenced stops)
            #   actual_clock  -> how the day really runs: greedy request-order
            #                    routing takes ~15-25% longer per leg, and that
            #                    drift accumulates, making later jobs run late.
            shift_start = day.replace(hour=8, minute=0, second=0, microsecond=0)
            planned_clock = shift_start
            actual_clock = shift_start
            prev_lat, prev_lon = DEPOT[1], DEPOT[2]

            for _ in range(n_jobs):
                job_counter += 1
                job_id = f"J{job_counter:06d}"
                zone = rng.choices(
                    list(SERVICE_ZONES.keys()),
                    weights=[3, 3, 2, 2, 4],  # Central busiest
                )[0]
                pickup_addr, plat, plon = random_address(rng, zone)

                size_label = rng.choices(
                    list(LOAD_SIZES.keys()),
                    weights=[2, 4, 4, 2, 1],
                )[0]
                load_cy, base_price = LOAD_SIZES[size_label]
                price = round(base_price * rng.uniform(0.95, 1.15), 2)

                # Optimal leg from the previous stop (same estimator the
                # analytics layer uses, so actual-vs-optimal is consistent).
                optimal_leg = optimal_drive_minutes(prev_lat, prev_lon, plat, plon)

                # Greedy real-world routing is ~4-24% longer than optimal
                # (mean ~1.13 => ~15% of drive time is recoverable by better
                # stop sequencing). Occasional traffic adds a one-off delay.
                inefficiency = rng.uniform(1.04, 1.22)
                actual_leg = optimal_leg * inefficiency + rng.uniform(0, 2)
                if rng.random() < 0.04:  # occasional traffic incident on this leg
                    actual_leg += rng.uniform(8, 20)

                # On-site work scales with load; plan assumes the average.
                # ~1 in 9 jobs overruns (more junk than the estimate) and pushes
                # the rest of the day's schedule later.
                planned_onsite = load_cy * 3.2 + 15
                actual_onsite = load_cy * rng.uniform(2.6, 3.9) + rng.uniform(10, 20)
                if rng.random() < 0.11:
                    actual_onsite += rng.uniform(15, 40)

                # Promised 75-min window from the planned arrival (15 min early
                # to 60 min after), requested the day before.
                planned_arrival = planned_clock + timedelta(minutes=optimal_leg)
                window_start = planned_arrival - timedelta(minutes=15)
                window_end = planned_arrival + timedelta(minutes=60)
                requested_at = day - timedelta(days=1) + timedelta(
                    hours=rng.randint(8, 18), minutes=rng.randint(0, 59)
                )

                # Actual execution
                depart_time = actual_clock
                arrival = depart_time + timedelta(minutes=actual_leg)
                completion = arrival + timedelta(minutes=actual_onsite)

                jobs.append({
                    "job_id": job_id,
                    "truck_id": truck["truck_id"],
                    "requested_at": requested_at.isoformat(sep=" ", timespec="minutes"),
                    "window_start": window_start.isoformat(sep=" ", timespec="minutes"),
                    "window_end": window_end.isoformat(sep=" ", timespec="minutes"),
                    "depart_time": depart_time.isoformat(sep=" ", timespec="minutes"),
                    "arrival_time": arrival.isoformat(sep=" ", timespec="minutes"),
                    "completion_time": completion.isoformat(sep=" ", timespec="minutes"),
                    "prev_lat": round(prev_lat, 6),
                    "prev_lng": round(prev_lon, 6),
                    "pickup_address": pickup_addr,
                    "pickup_lat": plat,
                    "pickup_lng": plon,
                    "dropoff_address": DEPOT[0],
                    "dropoff_lat": DEPOT[1],
                    "dropoff_lng": DEPOT[2],
                    "service_zone": zone,
                    "load_size_label": size_label,
                    "load_size_cy": load_cy,
                    "price_usd": price,
                    "status": "completed" if rng.random() > 0.02 else "cancelled",
                })

                # emit GPS pings every ~5 min from depart_time to completion
                t = depart_time
                while t <= completion:
                    frac = (t - depart_time).total_seconds() / max(
                        1, (arrival - depart_time).total_seconds()
                    )
                    if frac <= 1:  # en route
                        glat = prev_lat + (plat - prev_lat) * frac
                        glon = prev_lon + (plon - prev_lon) * frac
                        speed = rng.uniform(15, 35)
                    else:  # on site (idle engine)
                        glat, glon, speed = plat, plon, 0.0
                    gps.append({
                        "truck_id": truck["truck_id"],
                        "ping_time": t.isoformat(sep=" ", timespec="minutes"),
                        "lat": round(glat, 6),
                        "lng": round(glon, 6),
                        "speed_mph": round(speed, 1),
                    })
                    t += timedelta(minutes=5)

                # Advance both clocks (+ loading/admin buffer).
                planned_clock = planned_arrival + timedelta(minutes=planned_onsite + 10)
                actual_clock = completion + timedelta(minutes=rng.randint(5, 18))
                prev_lat, prev_lon = plat, plon

    jobs_df = pd.DataFrame(jobs)
    gps_df = pd.DataFrame(gps)
    trucks_df = pd.DataFrame(TRUCKS)

    os.makedirs(RAW_DIR, exist_ok=True)
    jobs_df.to_csv(os.path.join(RAW_DIR, "jobs_raw.csv"), index=False)
    gps_df.to_csv(os.path.join(RAW_DIR, "gps_logs.csv"), index=False)
    trucks_df.to_csv(os.path.join(RAW_DIR, "trucks.csv"), index=False)

    print(f"Generated {len(jobs_df):,} jobs, {len(gps_df):,} GPS pings, "
          f"{len(trucks_df)} trucks over {days} days")
    print(f"  -> {os.path.normpath(RAW_DIR)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate synthetic dispatch data")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    generate(args.days, args.seed)
