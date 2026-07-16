-- Route efficiency: actual vs. optimal drive time per leg.
-- Every job carries the leg it was reached by (depot->first stop, then
-- stop->stop), each with an actual and an optimal drive time. The recoverable
-- share of total drive time is the headline "reduce drive time by X%"
-- opportunity from better stop sequencing.

WITH legs AS (
    SELECT
        actual_drive_min,
        optimal_drive_min
    FROM fact_jobs
    WHERE optimal_drive_min IS NOT NULL
      AND actual_drive_min  IS NOT NULL
)
SELECT
    COUNT(*)                                                    AS inter_job_legs,
    ROUND(SUM(actual_drive_min), 0)                             AS total_actual_min,
    ROUND(SUM(optimal_drive_min), 0)                            AS total_optimal_min,
    ROUND(SUM(actual_drive_min) - SUM(optimal_drive_min), 0)    AS recoverable_min,
    ROUND(100.0 * (SUM(actual_drive_min) - SUM(optimal_drive_min))
          / SUM(actual_drive_min), 1)                           AS recoverable_pct,
    ROUND(AVG(actual_drive_min), 1)                             AS avg_actual_leg_min,
    ROUND(AVG(optimal_drive_min), 1)                            AS avg_optimal_leg_min
FROM legs;
