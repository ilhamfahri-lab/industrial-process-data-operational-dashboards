-- ============================================================================
-- 04_validation_queries.sql
-- Data Integrity & KPI Sanity Checks
-- ============================================================================

-- 1. Cek sinkronisasi downtime vs actual_run_time (harus return 0 baris)
SELECT
    prod_date, shift_id, station_id,
    planned_time_min, actual_run_time_min, unplanned_downtime_min,
    (planned_time_min - unplanned_downtime_min - actual_run_time_min) AS diff_min
FROM vw_daily_oee
WHERE ABS(planned_time_min - unplanned_downtime_min - actual_run_time_min) > 0.01;

-- 2. Ringkasan Takt Time Bottleneck & Before vs. After PDCA
SELECT
    period_phase, station_id, station_name,
    actual_cycle_time_sec, target_takt_time_sec,
    takt_variance_sec, oee_pct, defect_rate_pct, bottleneck_status
FROM vw_takt_bottleneck
ORDER BY period_phase, station_order;

-- 3. Analisis Pareto 80/20 Unplanned Downtime (Baseline Jan–Feb) dengan Window Function
WITH baseline_dt AS (
    SELECT
        dc.reason_id,
        dc.category,
        dc.reason_desc,
        ROUND(SUM(e.downtime_min), 1) AS total_downtime_min
    FROM fact_downtime_events e
    JOIN dim_downtime_codes dc ON e.reason_id = dc.reason_id
    WHERE e.is_unplanned = TRUE
      AND e.prod_date < DATE '2026-03-01'
    GROUP BY dc.reason_id, dc.category, dc.reason_desc
)
SELECT
    reason_id,
    category,
    reason_desc,
    total_downtime_min,
    ROUND(total_downtime_min / SUM(total_downtime_min) OVER () * 100, 1) AS share_pct,
    ROUND(
        SUM(total_downtime_min) OVER (ORDER BY total_downtime_min DESC)
        / SUM(total_downtime_min) OVER () * 100,
        1
    ) AS cumulative_pct
FROM baseline_dt
ORDER BY total_downtime_min DESC;