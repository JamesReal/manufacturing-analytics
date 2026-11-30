-- Relational schema (SQLite syntax; portable to Postgres with minor type changes)
CREATE TABLE shifts(shift_id INTEGER PRIMARY KEY, shift_name TEXT, start_time TEXT, end_time TEXT, supervisor_team TEXT);
CREATE TABLE production_lines(line_id INTEGER PRIMARY KEY, line_name TEXT, line_type TEXT, unit_type TEXT, rated_speed_units_per_min REAL, operating_hours_per_shift REAL);
CREATE TABLE products(sku TEXT PRIMARY KEY, product_name TEXT, category TEXT, pack_format TEXT, unit_volume_hl REAL);
CREATE TABLE sku_line_rates(sku TEXT REFERENCES products, line_id INTEGER REFERENCES production_lines, std_rate_units_per_min REAL, ideal_cycle_sec REAL, PRIMARY KEY(sku,line_id));
CREATE TABLE assets(asset_id INTEGER PRIMARY KEY, asset_name TEXT, area TEXT, line_id INTEGER REFERENCES production_lines);
CREATE TABLE batches(batch_id TEXT PRIMARY KEY, beer_style TEXT, bbt_tank TEXT, batch_volume_hl REAL, centrifuged_at TEXT, qa_status TEXT);
CREATE TABLE production_orders(order_id TEXT PRIMARY KEY, batch_id TEXT REFERENCES batches, sku TEXT REFERENCES products, line_id INTEGER REFERENCES production_lines, planned_qty_units INTEGER, planned_start TEXT, planned_end TEXT, priority TEXT, status TEXT);
CREATE TABLE production_runs(run_id INTEGER PRIMARY KEY, order_id TEXT REFERENCES production_orders, line_id INTEGER REFERENCES production_lines, shift_id INTEGER REFERENCES shifts, start_ts TEXT, end_ts TEXT, scheduled_min INTEGER, actual_qty_units INTEGER);
CREATE TABLE downtime_events(event_id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES production_runs, asset_id INTEGER REFERENCES assets, reason TEXT, category TEXT, start_ts TEXT, end_ts TEXT, duration_min INTEGER);
CREATE TABLE quality_records(run_id INTEGER PRIMARY KEY REFERENCES production_runs, total_units INTEGER, good_units INTEGER, reject_units INTEGER, rework_units INTEGER, primary_defect TEXT);
CREATE INDEX ix_runs_line ON production_runs(line_id,start_ts); CREATE INDEX ix_dt_run ON downtime_events(run_id);
