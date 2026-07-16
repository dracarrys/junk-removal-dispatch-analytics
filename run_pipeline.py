"""
End-to-end pipeline orchestrator.

    Ingest  -> generate_data.py   (raw CSV extracts)
    Transform -> clean_transform.py (Pandas cleaning & joins)
    Model   -> load_model.py      (SQL star schema in SQLite)
    Analyze -> analytics.py       (SQL metrics + dashboard charts)

Run:  python run_pipeline.py [--days 30] [--seed 42]
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import generate_data
import clean_transform
import load_model
import analytics


def step(n, title):
    print(f"\n{'='*70}\n[{n}/4] {title}\n{'='*70}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    step(1, "INGEST  — generate raw dispatch data")
    generate_data.generate(args.days, args.seed)

    step(2, "TRANSFORM — clean & join (Pandas)")
    clean_transform.main()

    step(3, "MODEL — build SQL star schema")
    load_model.build()

    step(4, "ANALYZE — run SQL analytics + render charts")
    analytics.main()

    print("\nPipeline complete. See outputs/ for metrics, charts, and findings.md")


if __name__ == "__main__":
    main()
