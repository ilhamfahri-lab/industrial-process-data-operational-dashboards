-- ============================================================================
-- 03_kpi_views.sql
-- Analytical SQL Views for Manufacturing KPIs:
--   1. vw_daily_oee             : Daily OEE (Availability, Performance, Quality)
--   2. vw_reliability_mtbf_mttr : MTBF & MTTR (Equipment & All Unplanned Stops)
--   3. vw_takt_bottleneck       : Line Balancing (Actual Cycle Time vs Takt Time)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- VIEW 1: Daily OEE per Date, Shift, and Station
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_daily_oee AS
WITH dt_summary AS (
    SELECT
        prod_date,
        shift_id,
        station_id,
        SUM(CASE WHEN is_unplanned THEN downtime_min ELSE 0 END)     AS unplanned_downtime_min,
        SUM(CASE WHEN NOT is_unplanned THEN downtime_min ELSE 0 END) AS planned_downtime_min
    FROM fact_downtime_events
    GROUP BY prod_date, shift_id, station_id
),
base_metrics AS (
    SELECT
        p.log_id,
        p.prod_date,
        TO_CHAR(p.prod_date, 'YYYY-MM')            AS year_month,
        DATE_TRUNC('week', p.prod_date)::DATE      AS week_start,
        p.period_phase,
        p.shift_id,
        sh.shift_name,
        p.station_id,
        st.station_name,
        st.station_order,
        p.planned_time_min,
        p.actual_run_time_min,
        COALESCE(dt.unplanned_downtime_min, 0)     AS unplanned_downtime_min,
        COALESCE(dt.planned_downtime_min, 0)       AS planned_downtime_min,
        st.target_output_per_shift,
        p.total_units,
        p.good_units,
        p.defect_units,
        st.ideal_cycle_time_sec,
        st.target_takt_time_sec,
        (p.actual_run_time_min / NULLIF(p.planned_time_min, 0))                                      AS availability_ratio,
        ((p.total_units * st.ideal_cycle_time_sec)::NUMERIC / NULLIF(p.actual_run_time_min * 60, 0)) AS performance_ratio,
        (p.good_units::NUMERIC / NULLIF(p.total_units, 0))                                           AS quality_ratio
    FROM fact_production_logs p
    JOIN dim_stations st ON p.station_id = st.station_id
    JOIN dim_shifts   sh ON p.shift_id   = sh.shift_id
    LEFT JOIN dt_summary dt
           ON p.prod_date  = dt.prod_date
          AND p.shift_id   = dt.shift_id
          AND p.station_id = dt.station_id
)
SELECT
    log_id,
    prod_date,
    year_month,
    week_start,
    period_phase,
    shift_id,
    shift_name,
    station_id,
    station_name,
    station_order,
    planned_time_min,
    actual_run_time_min,
    unplanned_downtime_min,
    planned_downtime_min,
    target_output_per_shift,
    total_units,
    good_units,
    defect_units,
    ideal_cycle_time_sec,
    target_takt_time_sec,
    ROUND(availability_ratio * 100, 2)                                       AS availability_pct,
    ROUND(performance_ratio * 100, 2)                                        AS performance_pct,
    ROUND(quality_ratio * 100, 2)                                            AS quality_pct,
    ROUND((defect_units::NUMERIC / NULLIF(total_units, 0)) * 100, 2)         AS defect_rate_pct,
    ROUND((availability_ratio * performance_ratio * quality_ratio) * 100, 2) AS oee_pct,
    CASE
        WHEN (availability_ratio * performance_ratio * quality_ratio) >= 0.85 THEN 'On Target (>=85%)'
        WHEN (availability_ratio * performance_ratio * quality_ratio) >= 0.75 THEN 'Warning (75-85%)'
        ELSE 'Critical (<75%)'
    END AS oee_status
FROM base_metrics;


-- ----------------------------------------------------------------------------
-- VIEW 2: Reliability KPIs (MTBF & MTTR) by Phase, Station, and Shift
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_reliability_mtbf_mttr AS
WITH prod_agg AS (
    SELECT
        p.period_phase,
        p.station_id,
        st.station_name,
        st.station_order,
        p.shift_id,
        sh.shift_name,
        SUM(p.actual_run_time_min) AS total_operating_min
    FROM fact_production_logs p
    JOIN dim_stations st ON p.station_id = st.station_id
    JOIN dim_shifts   sh ON p.shift_id   = sh.shift_id
    GROUP BY p.period_phase, p.station_id, st.station_name, st.station_order, p.shift_id, sh.shift_name
),
dt_agg AS (
    SELECT
        p.period_phase,
        e.station_id,
        e.shift_id,
        SUM(CASE WHEN e.is_unplanned AND dc.category = 'Equipment' THEN 1 ELSE 0 END)              AS equipment_failures,
        SUM(CASE WHEN e.is_unplanned AND dc.category = 'Equipment' THEN e.downtime_min ELSE 0 END) AS equipment_downtime_min,
        SUM(CASE WHEN e.is_unplanned THEN 1 ELSE 0 END)                                            AS all_unplanned_events,
        SUM(CASE WHEN e.is_unplanned THEN e.downtime_min ELSE 0 END)                               AS all_unplanned_downtime_min
    FROM fact_downtime_events e
    JOIN dim_downtime_codes dc ON e.reason_id = dc.reason_id
    JOIN fact_production_logs p
      ON e.prod_date  = p.prod_date
     AND e.shift_id   = p.shift_id
     AND e.station_id = p.station_id
    GROUP BY p.period_phase, e.station_id, e.shift_id
)
SELECT
    pa.period_phase,
    pa.station_id,
    pa.station_name,
    pa.station_order,
    pa.shift_id,
    pa.shift_name,
    ROUND(pa.total_operating_min / 60.0, 2)                                                                AS total_operating_hrs,
    COALESCE(da.equipment_failures, 0)                                                                     AS equipment_failures,
    ROUND(COALESCE(da.equipment_downtime_min, 0), 2)                                                       AS equipment_downtime_min,
    ROUND((pa.total_operating_min / 60.0) / NULLIF(COALESCE(da.equipment_failures, 0), 0), 2)              AS mtbf_equipment_hrs,
    ROUND(COALESCE(da.equipment_downtime_min, 0) / NULLIF(COALESCE(da.equipment_failures, 0), 0), 2)       AS mttr_equipment_min,
    COALESCE(da.all_unplanned_events, 0)                                                                   AS all_unplanned_events,
    ROUND(COALESCE(da.all_unplanned_downtime_min, 0), 2)                                                   AS all_unplanned_downtime_min,
    ROUND((pa.total_operating_min / 60.0) / NULLIF(COALESCE(da.all_unplanned_events, 0), 0), 2)            AS mtbf_all_unplanned_hrs,
    ROUND(COALESCE(da.all_unplanned_downtime_min, 0) / NULLIF(COALESCE(da.all_unplanned_events, 0), 0), 2) AS mttr_all_unplanned_min
FROM prod_agg pa
LEFT JOIN dt_agg da
       ON pa.period_phase = da.period_phase
      AND pa.station_id   = da.station_id
      AND pa.shift_id     = da.shift_id;


-- ----------------------------------------------------------------------------
-- VIEW 3: Takt Time Bottleneck & Before vs. After PDCA Summary
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_takt_bottleneck AS
WITH station_agg AS (
    SELECT
        p.period_phase,
        s.station_id,
        s.station_name,
        s.station_order,
        s.ideal_cycle_time_sec,
        s.target_takt_time_sec,
        COUNT(*)                                                            AS total_shifts,
        SUM(p.planned_time_min)                                             AS total_planned_min,
        SUM(p.actual_run_time_min)                                          AS total_run_min,
        SUM(s.target_output_per_shift)                                      AS total_target_units,
        SUM(p.total_units)                                                  AS total_output_units,
        SUM(p.good_units)                                                   AS total_good_units,
        SUM(p.defect_units)                                                 AS total_defect_units,
        (SUM(p.actual_run_time_min) * 60.0) / NULLIF(SUM(p.total_units), 0) AS actual_ct_sec,
        (SUM(p.planned_time_min) * 60.0) / NULLIF(SUM(p.total_units), 0)    AS effective_ct_sec
    FROM fact_production_logs p
    JOIN dim_stations s ON p.station_id = s.station_id
    GROUP BY
        p.period_phase,
        s.station_id,
        s.station_name,
        s.station_order,
        s.ideal_cycle_time_sec,
        s.target_takt_time_sec
)
SELECT
    period_phase,
    station_id,
    station_name,
    station_order,
    total_shifts,
    total_target_units,
    total_output_units,
    total_good_units,
    total_defect_units,
    ideal_cycle_time_sec,
    target_takt_time_sec,
    ROUND(actual_ct_sec, 1)                                                                                    AS actual_cycle_time_sec,
    ROUND(effective_ct_sec, 1)                                                                                 AS effective_cycle_time_sec,
    ROUND(actual_ct_sec - target_takt_time_sec, 1)                                                             AS takt_variance_sec,
    ROUND((actual_ct_sec / NULLIF(target_takt_time_sec, 0)) * 100, 1)                                          AS takt_utilization_pct,
    ROUND(((total_good_units * ideal_cycle_time_sec)::NUMERIC / NULLIF(total_planned_min * 60.0, 0)) * 100, 2) AS oee_pct,
    ROUND((total_defect_units::NUMERIC / NULLIF(total_output_units, 0)) * 100, 2)                              AS defect_rate_pct,
    CASE
        WHEN actual_ct_sec > target_takt_time_sec          THEN 'Bottleneck (> Takt)'
        WHEN actual_ct_sec >= target_takt_time_sec * 0.95  THEN 'Near Limit (95-100% Takt)'
        ELSE 'Balanced (< 95% Takt)'
    END AS bottleneck_status
FROM station_agg;