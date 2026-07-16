-- ============================================================================
-- Star schema for junk-removal & hauling dispatch analytics.
-- Written to be PostgreSQL-compatible; also runs on SQLite (the pipeline loads
-- it into a local SQLite file so it executes with no database server).
-- ============================================================================

DROP TABLE IF EXISTS fact_jobs;
DROP TABLE IF EXISTS dim_truck;
DROP TABLE IF EXISTS dim_location;
DROP TABLE IF EXISTS dim_datetime;

-- --- Dimensions -------------------------------------------------------------

CREATE TABLE dim_truck (
    truck_id     TEXT PRIMARY KEY,
    driver       TEXT NOT NULL,
    capacity_cy  NUMERIC NOT NULL          -- capacity in cubic yards
);

CREATE TABLE dim_location (
    location_id   INTEGER PRIMARY KEY,
    address       TEXT NOT NULL,
    lat           NUMERIC NOT NULL,
    lng           NUMERIC NOT NULL,
    service_zone  TEXT NOT NULL             -- North/South/East/West/Central/Depot
);

CREATE TABLE dim_datetime (
    date_id       INTEGER PRIMARY KEY,      -- YYYYMMDD
    date          TEXT NOT NULL,
    day_of_week   TEXT NOT NULL,
    is_weekend    BOOLEAN NOT NULL,
    week_of_year  INTEGER NOT NULL,
    month         INTEGER NOT NULL
);

-- --- Fact -------------------------------------------------------------------

CREATE TABLE fact_jobs (
    job_id              TEXT PRIMARY KEY,
    truck_id            TEXT NOT NULL REFERENCES dim_truck(truck_id),
    pickup_location_id  INTEGER NOT NULL REFERENCES dim_location(location_id),
    dropoff_location_id INTEGER NOT NULL REFERENCES dim_location(location_id),
    date_id             INTEGER NOT NULL REFERENCES dim_datetime(date_id),
    job_hour            INTEGER,
    requested_at        TIMESTAMP,
    window_start        TIMESTAMP,
    window_end          TIMESTAMP,
    arrival_time        TIMESTAMP,
    completion_time     TIMESTAMP,
    completion_minutes  NUMERIC,            -- on-site work time
    on_time             INTEGER,            -- 1 = arrived within promised window
    minutes_late        NUMERIC,
    actual_drive_min    NUMERIC,            -- observed inter-job drive time (GPS)
    optimal_drive_min   NUMERIC,            -- best-case drive time (routing engine)
    load_size_cy        NUMERIC,
    load_size_label     TEXT,
    price_usd           NUMERIC,
    service_zone        TEXT
);

CREATE INDEX idx_fact_truck ON fact_jobs(truck_id);
CREATE INDEX idx_fact_date  ON fact_jobs(date_id);
CREATE INDEX idx_fact_zone  ON fact_jobs(service_zone);
