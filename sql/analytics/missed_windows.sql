-- Missed / delayed pickup windows by service zone.
-- A job is "missed" when the truck arrived after the promised window end
-- (beyond the 15-minute grace already applied in on_time).

SELECT
    f.service_zone,
    COUNT(*)                                             AS jobs,
    SUM(CASE WHEN f.on_time = 0 THEN 1 ELSE 0 END)       AS missed_jobs,
    ROUND(100.0 * SUM(CASE WHEN f.on_time = 0 THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                         AS missed_pct,
    ROUND(AVG(CASE WHEN f.minutes_late > 0 THEN f.minutes_late END), 1)
                                                         AS avg_minutes_late_when_late
FROM fact_jobs f
GROUP BY f.service_zone
ORDER BY missed_pct DESC;
