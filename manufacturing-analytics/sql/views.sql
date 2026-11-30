-- Analytical views: these feed Power BI (and the web dashboard). Run order matters.
CREATE VIEW vw_run_facts AS
WITH dt AS (SELECT run_id,
  SUM(CASE WHEN category='Planned' THEN duration_min ELSE 0 END) AS planned_min,
  SUM(CASE WHEN category<>'Planned' THEN duration_min ELSE 0 END) AS unplanned_min
  FROM downtime_events GROUP BY run_id)
SELECT r.run_id, r.order_id, l.line_name, s.shift_name, r.start_ts, r.end_ts, date(r.start_ts) AS run_date,
 CAST(julianday(date(r.start_ts))-julianday('2026-08-21') AS INTEGER) AS day_idx, o.sku, p.unit_volume_hl,
 r.scheduled_min - COALESCE(dt.planned_min,0) AS ppt_min,                       -- planned production time
 COALESCE(dt.unplanned_min,0) AS unplanned_min,
 r.scheduled_min - COALESCE(dt.planned_min,0) - COALESCE(dt.unplanned_min,0) AS run_min,
 k.std_rate_units_per_min, k.std_rate_units_per_min*p.unit_volume_hl AS ideal_hl_per_min,
 q.total_units, q.good_units, q.reject_units, q.rework_units,
 q.total_units*p.unit_volume_hl AS total_hl, q.good_units*p.unit_volume_hl AS good_hl,
 q.reject_units*p.unit_volume_hl AS reject_hl, q.rework_units*p.unit_volume_hl AS rework_hl,
 ROUND(r.scheduled_min*k.std_rate_units_per_min*0.78) AS planned_units,          -- plan = 70% of ideal 8h output
 ROUND(r.scheduled_min*k.std_rate_units_per_min*0.78)*p.unit_volume_hl AS planned_hl
FROM production_runs r
JOIN production_orders o ON o.order_id=r.order_id JOIN production_lines l ON l.line_id=r.line_id
JOIN shifts s ON s.shift_id=r.shift_id JOIN products p ON p.sku=o.sku
JOIN sku_line_rates k ON k.sku=o.sku AND k.line_id=r.line_id
JOIN quality_records q ON q.run_id=r.run_id LEFT JOIN dt ON dt.run_id=r.run_id;

CREATE VIEW vw_downtime_facts AS
SELECT d.event_id, d.run_id, f.day_idx, f.run_date, f.line_name, f.shift_name, f.sku, a.asset_name, a.area,
 d.reason, d.category, d.duration_min, d.start_ts
FROM downtime_events d JOIN vw_run_facts f ON f.run_id=d.run_id JOIN assets a ON a.asset_id=d.asset_id;

CREATE VIEW vw_kpi_daily AS   -- line x day OEE with rolling 7-run-day OEE (window functions)
WITH d AS (SELECT line_name, run_date, SUM(ppt_min) ppt, SUM(run_min) run, SUM(total_hl) hl, SUM(good_hl) good,
  SUM(run_min*ideal_hl_per_min) ideal, SUM(planned_hl) plan FROM vw_run_facts GROUP BY line_name, run_date)
SELECT line_name, run_date, hl, plan, 1.0*run/ppt AS availability, MIN(1.0,hl/ideal) AS performance, good/hl AS quality,
 (1.0*run/ppt)*MIN(1.0,hl/ideal)*(good/hl) AS oee,
 (1.0*SUM(run) OVER w/SUM(ppt) OVER w)*MIN(1.0,SUM(hl) OVER w/SUM(ideal) OVER w)*(SUM(good) OVER w/SUM(hl) OVER w) AS oee_7d
FROM d WINDOW w AS (PARTITION BY line_name ORDER BY run_date ROWS 6 PRECEDING);

CREATE VIEW vw_downtime_pareto AS
WITH t AS (SELECT reason, category, SUM(duration_min)/60.0 AS hours, COUNT(*) AS events FROM downtime_events GROUP BY reason, category)
SELECT reason, category, hours, events, RANK() OVER (ORDER BY hours DESC) AS rnk,
 SUM(hours) OVER (ORDER BY hours DESC)/SUM(hours) OVER () AS cum_pct FROM t;

CREATE VIEW vw_order_performance AS
WITH a AS (SELECT order_id, COUNT(*) AS n_runs, MAX(day_idx) AS last_day_idx, MAX(end_ts) AS actual_end, SUM(total_units) AS actual_units
  FROM vw_run_facts GROUP BY order_id),
b AS (SELECT o.order_id, o.sku, l.line_name, o.priority, o.status AS erp_status, p.unit_volume_hl, o.planned_qty_units,
  a.actual_units, a.n_runs, a.last_day_idx, o.planned_end, a.actual_end,
  (julianday(a.actual_end)-julianday(o.planned_end))*24.0 AS hours_late
  FROM production_orders o JOIN a ON a.order_id=o.order_id JOIN production_lines l ON l.line_id=o.line_id JOIN products p ON p.sku=o.sku)
SELECT order_id, sku, line_name, priority, n_runs, last_day_idx, planned_qty_units, actual_units,
 actual_units-planned_qty_units AS variance_units, ROUND(100.0*(actual_units-planned_qty_units)/planned_qty_units,1) AS variance_pct,
 planned_qty_units*unit_volume_hl AS planned_hl, actual_units*unit_volume_hl AS actual_hl, planned_end, actual_end, ROUND(hours_late,1) AS hours_late,
 CASE WHEN erp_status='Open' THEN 'Open overdue' WHEN actual_units<0.90*planned_qty_units THEN 'Short-closed'
      WHEN hours_late>2 THEN 'Complete late' ELSE 'Complete on time' END AS schedule_status,
 CASE WHEN erp_status='Open' THEN ROUND(julianday('2026-11-19')-julianday(planned_end),1)
      WHEN hours_late>2 THEN ROUND(hours_late/24.0,1) ELSE 0 END AS days_overdue
FROM b;

CREATE VIEW vw_line_shift_oee AS
WITH g AS (SELECT line_name, shift_name, 1.0*SUM(run_min)/SUM(ppt_min) AS a, MIN(1.0,SUM(total_hl)/SUM(run_min*ideal_hl_per_min)) AS p,
  SUM(good_hl)/SUM(total_hl) AS q, 1.0*SUM(reject_hl)/SUM(total_hl) AS scrap FROM vw_run_facts GROUP BY line_name, shift_name)
SELECT line_name, shift_name, a AS availability, p AS performance, q AS quality, a*p*q AS oee, scrap, RANK() OVER (ORDER BY a*p*q) AS worst_rank FROM g;
