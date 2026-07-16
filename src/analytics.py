"""
Run the analytics SQL against the star schema, print the results, export each
result set to outputs/, and render dashboard charts (matplotlib) that stand in
for the Power BI report when reviewing outside Power BI.

Outputs:
  outputs/metrics/*.csv         one CSV per analytics query
  outputs/charts/*.png          utilization, zone completion, route efficiency
  outputs/findings.md           auto-generated headline findings
"""

from __future__ import annotations

import os
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..")
DB_PATH = os.path.join(ROOT, "outputs", "dispatch.db")
SQL_DIR = os.path.join(ROOT, "sql", "analytics")
METRICS = os.path.join(ROOT, "outputs", "metrics")
CHARTS = os.path.join(ROOT, "outputs", "charts")

QUERIES = [
    "truck_utilization",
    "zone_completion_time",
    "missed_windows",
    "route_efficiency",
]

ACCENT = "#2f7d5b"
ACCENT2 = "#c44e34"
GRID = "#d9d9d9"


def _run(con, name) -> pd.DataFrame:
    with open(os.path.join(SQL_DIR, f"{name}.sql"), "r", encoding="utf-8") as fh:
        sql = fh.read()
    return pd.read_sql_query(sql, con)


def _style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_utilization(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    colors = [ACCENT2 if r < 0.5 else ACCENT for r in df["utilization_rate"]]
    ax.bar(df["truck_id"], df["utilization_rate"], color=colors)
    ax.axhline(0.5, color="#555", linestyle="--", linewidth=1)
    ax.text(len(df) - 0.5, 0.51, "50% target", ha="right", color="#555", fontsize=9)
    ax.set_ylabel("Utilization rate")
    ax.set_title("Daily truck utilization (red = under 50%)")
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(CHARTS, "truck_utilization.png"), dpi=130)
    plt.close(fig)


def chart_zone(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(df["service_zone"], df["avg_completion_min"], color=ACCENT)
    ax.set_xlabel("Avg on-site completion time (min)")
    ax.set_title("Average job completion time by service zone")
    ax.invert_yaxis()
    _style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(os.path.join(CHARTS, "zone_completion_time.png"), dpi=130)
    plt.close(fig)


def chart_route(df: pd.DataFrame):
    row = df.iloc[0]
    fig, ax = plt.subplots(figsize=(6, 4.5))
    bars = ax.bar(
        ["Actual", "Optimal"],
        [row["total_actual_min"], row["total_optimal_min"]],
        color=[ACCENT2, ACCENT],
    )
    ax.set_ylabel("Total inter-job drive time (min)")
    ax.set_title(f"Route efficiency — {row['recoverable_pct']:.0f}% recoverable")
    for b, v in zip(bars, [row["total_actual_min"], row["total_optimal_min"]]):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:,.0f}",
                ha="center", va="bottom", fontsize=10)
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(CHARTS, "route_efficiency.png"), dpi=130)
    plt.close(fig)


def write_findings(results: dict):
    util = results["truck_utilization"]
    route = results["route_efficiency"].iloc[0]
    miss = results["missed_windows"]

    under = util[util["utilization_rate"] < 0.5]
    overall_missed = (
        miss["missed_jobs"].sum() / miss["jobs"].sum() * 100 if miss["jobs"].sum() else 0
    )

    lines = [
        "# Key Findings (auto-generated)\n",
        f"- **Route efficiency:** {route['recoverable_pct']:.1f}% of inter-job drive "
        f"time is recoverable ({route['recoverable_min']:,.0f} of "
        f"{route['total_actual_min']:,.0f} minutes) by sequencing stops on optimal "
        f"rather than request-order routing.\n",
        f"- **Fleet utilization:** {len(under)} of {len(util)} trucks run below 50% "
        f"daily utilization "
        f"({', '.join(under['truck_id'].tolist()) if len(under) else 'none'}), "
        f"a clear job-rebalancing opportunity.\n",
        f"- **Pickup windows:** {overall_missed:.1f}% of jobs missed their promised "
        f"pickup window overall.\n",
        f"- **Avg on-site completion time:** "
        f"{results['zone_completion_time']['avg_completion_min'].mean():.1f} min "
        f"across zones.\n",
    ]
    with open(os.path.join(ROOT, "outputs", "findings.md"), "w", encoding="utf-8") as fh:
        fh.writelines(lines)


def main():
    os.makedirs(METRICS, exist_ok=True)
    os.makedirs(CHARTS, exist_ok=True)
    con = sqlite3.connect(DB_PATH)

    results = {}
    for q in QUERIES:
        df = _run(con, q)
        results[q] = df
        df.to_csv(os.path.join(METRICS, f"{q}.csv"), index=False)
        print(f"\n=== {q} ===")
        print(df.to_string(index=False))

    con.close()

    chart_utilization(results["truck_utilization"])
    chart_zone(results["zone_completion_time"])
    chart_route(results["route_efficiency"])
    write_findings(results)
    print(f"\nCharts + metrics written to {os.path.normpath(os.path.join(ROOT, 'outputs'))}")


if __name__ == "__main__":
    main()
