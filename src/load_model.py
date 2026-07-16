"""
Build the SQL star schema and load the processed dimension/fact tables.

Uses SQLite (stdlib) so the model runs with no database server. The DDL in
sql/schema.sql is PostgreSQL-compatible; to target Postgres instead, point a
loader at the same CSVs and run the same schema + analytics SQL.

Output: outputs/dispatch.db
"""

from __future__ import annotations

import os
import sqlite3

import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..")
PROC = os.path.join(ROOT, "data", "processed")
SCHEMA = os.path.join(ROOT, "sql", "schema.sql")
DB_PATH = os.path.join(ROOT, "outputs", "dispatch.db")

TABLES = ["dim_truck", "dim_location", "dim_datetime", "fact_jobs"]


def build():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON;")

    with open(SCHEMA, "r", encoding="utf-8") as fh:
        con.executescript(fh.read())

    for tbl in TABLES:
        df = pd.read_csv(os.path.join(PROC, f"{tbl}.csv"))
        df.to_sql(tbl, con, if_exists="append", index=False)
        print(f"  loaded {tbl}: {len(df):,} rows")

    con.commit()
    con.close()
    print(f"  -> {os.path.normpath(DB_PATH)}")


if __name__ == "__main__":
    build()
