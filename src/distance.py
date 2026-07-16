"""
Distance / drive-time estimation.

Two backends:
  * "google"    - Google Maps Distance Matrix API (used when GOOGLE_MAPS_API_KEY
                  is set). Returns real road distance & duration.
  * "haversine" - offline great-circle estimate with a road-network correction
                  factor. Default, so the pipeline runs with zero credentials.

The rest of the pipeline calls `optimal_drive_minutes(...)` and doesn't care
which backend answered.
"""

from __future__ import annotations

import math
import os

# straight-line -> road distance fudge factor, and assumed average urban speed
ROAD_FACTOR = 1.35
AVG_SPEED_MPH = 24.0


def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    R = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _haversine_minutes(lat1, lon1, lat2, lon2) -> float:
    road_miles = haversine_miles(lat1, lon1, lat2, lon2) * ROAD_FACTOR
    return road_miles / AVG_SPEED_MPH * 60.0


def _google_minutes(lat1, lon1, lat2, lon2, api_key) -> float:
    # Imported lazily so `requests` isn't a hard dependency for offline runs.
    import requests

    url = "https://maps.googleapis.com/maps/api/distancematrix/json"
    params = {
        "origins": f"{lat1},{lon1}",
        "destinations": f"{lat2},{lon2}",
        "mode": "driving",
        "key": api_key,
    }
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    el = r.json()["rows"][0]["elements"][0]
    return el["duration"]["value"] / 60.0


def backend() -> str:
    return "google" if os.getenv("GOOGLE_MAPS_API_KEY") else "haversine"


def optimal_drive_minutes(lat1, lon1, lat2, lon2) -> float:
    """Best-case drive time between two points (used as the routing optimum)."""
    key = os.getenv("GOOGLE_MAPS_API_KEY")
    if key:
        try:
            return _google_minutes(lat1, lon1, lat2, lon2, key)
        except Exception:  # fall back gracefully on any API/network error
            pass
    return _haversine_minutes(lat1, lon1, lat2, lon2)
