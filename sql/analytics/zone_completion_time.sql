-- Average job completion (on-site work) time by service zone,
-- with volume and revenue context.

SELECT
    f.service_zone,
    COUNT(*)                              AS jobs,
    ROUND(AVG(f.completion_minutes), 1)   AS avg_completion_min,
    ROUND(AVG(f.load_size_cy), 1)         AS avg_load_cy,
    ROUND(AVG(f.price_usd), 2)            AS avg_price_usd,
    ROUND(SUM(f.price_usd), 2)            AS total_revenue_usd
FROM fact_jobs f
GROUP BY f.service_zone
ORDER BY avg_completion_min DESC;
