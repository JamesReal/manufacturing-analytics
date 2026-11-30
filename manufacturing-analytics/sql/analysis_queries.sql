-- Q1 Top 5 downtime reasons (Pareto)
SELECT reason, category, ROUND(hours,1) hours, events, ROUND(cum_pct,3) cum_pct FROM vw_downtime_pareto WHERE rnk<=5;
-- Q2 Lowest OEE line, last 30 days
WITH f AS (SELECT * FROM vw_run_facts WHERE run_date>date((SELECT MAX(run_date) FROM vw_run_facts),'-30 day')),
g AS (SELECT line_name, 1.0*SUM(run_min)/SUM(ppt_min)*MIN(1.0,SUM(total_hl)/SUM(run_min*ideal_hl_per_min))*SUM(good_hl)/SUM(total_hl) AS oee FROM f GROUP BY line_name)
SELECT line_name, ROUND(oee,3) oee, RANK() OVER (ORDER BY oee) AS worst_rank FROM g;
-- Q3 Scrap rate by SKU x shift (worst 6)
SELECT sku, shift_name, ROUND(100.0*SUM(reject_units)/SUM(total_units),2) scrap_pct, COUNT(*) runs, RANK() OVER (ORDER BY 1.0*SUM(reject_units)/SUM(total_units) DESC) rk FROM vw_run_facts GROUP BY sku, shift_name HAVING COUNT(*)>=6 ORDER BY rk LIMIT 6;
-- Q4 Orders most behind schedule
SELECT order_id, sku, line_name, priority, planned_qty_units, actual_units, variance_pct, days_overdue, schedule_status FROM vw_order_performance ORDER BY days_overdue DESC, variance_pct LIMIT 6;
-- Q5 Productive hours lost by line (availability + speed + quality)
SELECT line_name, ROUND(SUM(ppt_min-run_min)/60.0,0) AS avail_loss_h, ROUND(SUM(MAX(0,run_min-total_hl/ideal_hl_per_min))/60.0,0) AS speed_loss_h, ROUND(SUM((total_hl-good_hl)/ideal_hl_per_min)/60.0,0) AS quality_loss_h FROM vw_run_facts GROUP BY line_name;
-- Q6 Recurring failures: failures and average days between repeats
WITH b AS (SELECT line_name, reason, start_ts, LAG(start_ts) OVER (PARTITION BY line_name, reason ORDER BY start_ts) AS prev FROM vw_downtime_facts WHERE category='Breakdown')
SELECT line_name, reason, COUNT(*) failures, ROUND(AVG(julianday(start_ts)-julianday(prev)),1) avg_days_between FROM b GROUP BY line_name, reason HAVING COUNT(*)>=8 ORDER BY failures DESC LIMIT 6;
-- Q7 Output per operating hour by shift (hL/h)
SELECT shift_name, ROUND(SUM(total_hl)/(SUM(ppt_min)/60.0),1) hl_per_op_hour, ROUND(100.0*SUM(reject_hl)/SUM(total_hl),2) scrap_pct FROM vw_run_facts GROUP BY shift_name;
-- Q8 Week-over-week OEE change, latest 5 weeks
WITH w AS (SELECT strftime('%Y-%W',run_date) wk, SUM(total_hl) hl, SUM(planned_hl) pl, 1.0*SUM(run_min)/SUM(ppt_min) a, MIN(1.0,SUM(total_hl)/SUM(run_min*ideal_hl_per_min)) p, SUM(good_hl)/SUM(total_hl) q FROM vw_run_facts GROUP BY wk)
SELECT wk, ROUND(a*p*q,3) oee, ROUND(a*p*q-LAG(a*p*q) OVER (ORDER BY wk),3) oee_wow, ROUND(hl/pl,3) attainment FROM w ORDER BY wk DESC LIMIT 5;
-- Q9 Facility summary
SELECT ROUND(SUM(total_hl)) hl, ROUND(SUM(total_hl)/SUM(planned_hl),3) attainment, ROUND(1.0*SUM(run_min)/SUM(ppt_min),3) A, ROUND(MIN(1.0,SUM(total_hl)/SUM(run_min*ideal_hl_per_min)),3) P, ROUND(SUM(good_hl)/SUM(total_hl),3) Q, ROUND(SUM(reject_hl)/SUM(total_hl),4) scrap FROM vw_run_facts;
-- Q10 Share of unplanned downtime vs share of volume, by line
SELECT d.line_name, ROUND(1.0*d.m/(SELECT SUM(duration_min) FROM vw_downtime_facts WHERE category<>'Planned'),3) dt_share, ROUND(1.0*v.hl/(SELECT SUM(total_hl) FROM vw_run_facts),3) vol_share FROM (SELECT line_name, SUM(duration_min) m FROM vw_downtime_facts WHERE category<>'Planned' GROUP BY line_name) d JOIN (SELECT line_name, SUM(total_hl) hl FROM vw_run_facts GROUP BY line_name) v ON v.line_name=d.line_name;
-- Q11 Unplanned downtime by category (hours)
SELECT category, ROUND(SUM(duration_min)/60.0,0) h, COUNT(*) n FROM vw_downtime_facts WHERE category<>'Planned' GROUP BY category ORDER BY h DESC;
-- Q12 Avg changeover minutes by SKU (top 3)
SELECT sku, ROUND(AVG(duration_min),0) avg_min FROM vw_downtime_facts WHERE reason='Product changeover' GROUP BY sku ORDER BY avg_min DESC LIMIT 3;
-- Q13 Upstream waits as share of unplanned downtime, by line
SELECT line_name, ROUND(1.0*SUM(CASE WHEN category='Upstream' THEN duration_min END)/SUM(duration_min),3) upstream_share FROM vw_downtime_facts WHERE category<>'Planned' GROUP BY line_name;
-- Q14 Schedule status counts
SELECT schedule_status, COUNT(*) n FROM vw_order_performance GROUP BY schedule_status;
