-- Daily truck utilization rate.
-- Utilization = productive minutes (inter-job drive + on-site work) divided by
-- an 8-hour (480 min) scheduled shift, averaged across the truck's active days.
-- Trucks below 0.50 are under-utilized rebalancing candidates.

WITH per_day AS (
    SELECT
        f.truck_id,
        f.date_id,
        SUM(f.completion_minutes) + SUM(COALESCE(f.actual_drive_min, 0)) AS busy_minutes,
        COUNT(*) AS jobs
    FROM fact_jobs f
    GROUP BY f.truck_id, f.date_id
)
SELECT
    t.truck_id,
    t.driver,
    t.capacity_cy,
    COUNT(*)                                   AS active_days,
    ROUND(AVG(p.jobs), 2)                      AS avg_jobs_per_day,
    ROUND(AVG(p.busy_minutes), 1)              AS avg_busy_minutes,
    ROUND(AVG(p.busy_minutes) / 480.0, 3)      AS utilization_rate,
    CASE WHEN AVG(p.busy_minutes) / 480.0 < 0.50
         THEN 'UNDER-UTILIZED' ELSE 'ok' END   AS flag
FROM per_day p
JOIN dim_truck t ON t.truck_id = p.truck_id
GROUP BY t.truck_id, t.driver, t.capacity_cy
ORDER BY utilization_rate ASC;
