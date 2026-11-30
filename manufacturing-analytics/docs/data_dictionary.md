# Data dictionary
All timestamps are local plant time (`YYYY-MM-DD HH:MM:SS`). Data covers 2026-08-21 to 2026-11-18 (90 days). Volumes are in hectolitres (hL) so cans and kegs can be added together.

## Tables (CSV in `/data`, DDL in `sql/schema.sql`)
| Table (grain) | Column | Meaning |
|---|---|---|
| **shifts** (1 per shift) | shift_id, shift_name, start_time, end_time, supervisor_team | Day 06–14, Evening 14–22, Night 22–06; the team/supervisor rostered |
| **production_lines** (1 per line) | line_id, line_name | Can Line 1, Can Line 2, Keg Line |
| | line_type, unit_type | Can filler / Keg filler; counting unit (cans or kegs) |
| | rated_speed_units_per_min | Nameplate speed (360 / 220 cans/min; 0.9 kegs/min = 54 kegs/h) |
| | operating_hours_per_shift | Scheduled hours per shift (8) |
| **products** (1 per SKU) | sku, product_name, category | e.g. IPA-355C = Hazy IPA 12 oz can; style category |
| | pack_format, unit_volume_hl | Package and its volume in hL (355 mL = 0.00355, 473 mL = 0.00473, 30 L keg = 0.3, 50 L keg = 0.5) |
| **sku_line_rates** (SKU × line it can run) | std_rate_units_per_min | Standard (ideal) rate of that SKU on that line = line rated speed × style factor (foamy beers such as hazy IPA/stout fill slower) |
| | ideal_cycle_sec | 60 ÷ std_rate: seconds per unit at standard speed |
| **assets** (1 per equipment item) | asset_id, asset_name, area, line_id | Centrifuge CF-1, Bright Beer Tanks, CIP skid, CO2, packaging materials, and each line's filler/seamer/depalletizer/sleever/case packer; area = Centrifuge, Cellar, Utilities, Warehouse, Packaging |
| **batches** (1 per beer batch) | batch_id, beer_style, bbt_tank, batch_volume_hl | Beer batch that feeds an order; bright tank it sits in; volume = planned hL × 1.03 |
| | centrifuged_at, qa_status | When it was centrifuged (day before packaging) and QA release status |
| **production_orders** (1 per order) | order_id, batch_id, sku, line_id | Packaging order, the batch it consumes, SKU, line |
| | planned_qty_units | Σ planned units of its runs (see planned_units below) |
| | planned_start, planned_end | Scheduled window; slipped orders start 4–30 h later than planned, so actual end is later than planned end |
| | priority, status | High / Medium / Low; ERP status Open (produced <70% of plan) or Closed |
| **production_runs** (1 per shift run) | run_id, order_id, line_id, shift_id | Run identifiers |
| | start_ts, end_ts, scheduled_min | Shift slot; always 480 min; a line never has overlapping runs (validated) |
| | actual_qty_units | Units produced = quality_records.total_units (validated) |
| **downtime_events** (1 per stop) | event_id, run_id, asset_id | Stop, its run, the equipment responsible |
| | reason, category | Reason text; category = Planned / Changeover / Breakdown / Upstream / Material / Minor stop |
| | start_ts, end_ts, duration_min | Timing; events lie inside the run window and total ≤ 480 min (validated). Minor stops are logged as one aggregated event per run |
| **quality_records** (1 per run) | total_units, good_units, reject_units, rework_units | Good = total − rejects − rework |
| | primary_defect | Dominant defect: Underfill, Seam defect, High TPO (dissolved oxygen), Label, Keg leak |

## Derived columns in views (`sql/views.sql`)
| Column | Calculation |
|---|---|
| ppt_min | scheduled_min − Σ Planned downtime (Scheduled CIP, Planned PM) |
| unplanned_min | Σ duration of all non-Planned events |
| run_min | ppt_min − unplanned_min |
| ideal_hl_per_min | std_rate_units_per_min × unit_volume_hl |
| planned_units / planned_hl | ROUND(480 × std_rate × 0.78); × unit_volume_hl. 0.78 is the planning OEE assumption |
| total_hl, good_hl, reject_hl, rework_hl | units × unit_volume_hl |
| day_idx | Days since 2026-08-21 of the run start date |
| Availability | Σ run_min ÷ Σ ppt_min |
| Performance | MIN(1, Σ total_hl ÷ Σ(run_min × ideal_hl_per_min)) |
| Quality | Σ good_hl ÷ Σ total_hl |
| OEE | Availability × Performance × Quality, always on summed values, never an average of percentages |
| oee_7d (vw_kpi_daily) | Same formula over a rolling window of the last 7 run-days per line |
| hours_late (vw_order_performance) | (actual last run end − planned_end) in hours |
| schedule_status | Open overdue: ERP Open · Short-closed: produced <90% of plan · Complete late: ≥90% but >2 h late · Complete on time: otherwise |
| days_overdue | Open: days from planned_end to 2026-11-19; late: hours_late ÷ 24; else 0 |
| cum_pct (vw_downtime_pareto) | Running total of hours ÷ total hours, ordered by hours descending |
