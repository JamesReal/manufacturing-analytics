# Manufacturing Performance Analytics — SQL + Power BI + live dashboard

**Role:** operations analyst at a fictional craft-beverage plant (fermenters → **centrifuge** → **bright tanks** → **2 can lines + 1 keg line**).
**Question from management:** *"We have enough scheduled hours but keep missing plan. Where is the capacity going and what do we fix first?"*

**Live dashboard:** open `dashboard/index.html` (self-contained; host on GitHub Pages / Netlify, or use the claude.ai shared link). Data = SQL view output.


## Streamlit app (primary interface)
```
pip install -r requirements.txt
streamlit run app.py
```
Opens at http://localhost:8501. If `manufacturing.db` is missing, the app generates it on first launch.
Pages: Executive Summary (verdict, 30-second answer, prioritised action plan with estimated recoverable hL) · Operations Overview · Production Loss · Line & Shift · Orders · How It Works (data-flow diagram, lineage, worked OEE example, assumptions, SQL box). Every section has a plain-English caption and a "how this is derived" panel.

**Host it free (Streamlit Community Cloud):** push this folder to a public GitHub repo (keep `manufacturing.db`, `requirements.txt`, `.streamlit/`), go to share.streamlit.io, choose *New app*, select the repo, branch `main`, main file `app.py`, and deploy. Put the resulting URL at the top of your résumé/portfolio.

## What is in the project
| Path | Purpose |
|---|---|
| `generate_data.py` | Seeded simulator (seed 7) → SQLite DB, 10 CSVs, validation checks, runs the SQL, builds the dashboard |
| `sql/schema.sql` | 10-table relational schema (the 7 required tables + `sku_line_rates`, `assets`, `batches`) |
| `sql/views.sql` | Clean analytical views for Power BI: `vw_run_facts`, `vw_downtime_facts`, `vw_kpi_daily`, `vw_downtime_pareto`, `vw_order_performance`, `vw_line_shift_oee` |
| `sql/analysis_queries.sql` | The 8 analytical questions + summary queries (CTEs, window functions, RANK, LAG, rolling windows, Pareto, CASE) |
| `data/*.csv`, `manufacturing.db` | 458 runs, 967 downtime events, 234 orders over 90 days |
| `docs/data_dictionary.md` | Every field and every calculation, explicitly |
| `powerbi/measures.dax` | All DAX measures, relationships and conditional-format colour rule |
| `app.py` | Streamlit app (reads the SQL views) |
| `dashboard/` | Static HTML dashboard (template + build script that injects SQL output) |

Run: `python3 generate_data.py` (Python 3, no packages needed).

## Data integrity (asserted on every build)
Downtime sits inside its run window and never exceeds 480 min · good + rejects + rework = total · run quantity = quality total · no line runs two runs at once · every order links to a batch, SKU and line.

## Simulated story (planted, then *discovered* by the SQL)
Can Line 2 seamer jams, worst on Night · Night-shift rejects (seam defects) · hazy IPA foams and runs below standard on Can Line 2 · hard seltzer needs a long flush changeover · Can Line 1 is starved by the centrifuge on Day shift · Keg Line waits on bright-tank QA holds.

## Findings (90 days, from `analysis_queries.sql`)
1. **Plant misses plan on availability and speed, not quality.** 133,518 hL packaged = **93.6% of plan**; OEE **72.4%** vs 75% target = Availability 85.0% × Performance 88.0% × Quality 96.8%.
2. **Can Line 2 is the hidden bottleneck.** It produces 31% of volume but 47% of unplanned downtime, has the lowest OEE in the last 30 days (61.7% vs 77.2% Can Line 1 / 76.7% Keg), and loses ~476 equivalent production hours vs ~285 on Can Line 1.
3. **Seamer jams on Can Line 2 are a reliability problem, not bad luck:** 72 failures, one every ~1.3 days. Seamer jam is the #3 loss reason overall; three fault types cause ~78% of breakdown minutes.
4. **Changeovers are the largest unplanned loss category** (227 h, 36% of all lost hours). Hard seltzer averages ~84 min per changeover vs ~42 for other SKUs.
5. **Night shift scrap is 3.3% vs 1.6% on Day** (facility 2.2%); worst cells are Night × hazy IPA 16 oz, pilsner and lager 16 oz, mostly seam defects.
6. **Can Line 1 is starved, not broken:** ~24% of its unplanned downtime is waiting on the centrifuge/bright tanks.
7. **Schedule:** of 234 orders, 106 complete on time, 32 late, 82 short-closed, 14 open and overdue.

## Case study — recommendations for tomorrow
1. **Seamer maintenance on Can Line 2 (highest return).** Replace chucks/rollers on a fixed interval, add spares kit, trial a Night-shift seam-inspection every 2 hours. Target: halve seamer jams.
2. **Cut changeover time (SMED), starting with hard seltzer.** Pre-stage parts, run seltzer first in the week after a clean-down, and sequence SKUs light-to-dark so product changeovers stay near 30 min and format changes are batched.
3. **Decouple Can Line 1 from the centrifuge.** Schedule centrifuge runs to finish before Day-shift packaging and require a bright tank released by a fixed time; hold one BBT as buffer.
4. **Fix Night-shift quality.** Audit fill-level and seam checks, handover and training on Night; review TPO/oxygen controls on 16 oz cans.
5. **Re-baseline foamy SKUs.** Hazy IPA on Can Line 2 runs at ~71% of standard: trial filler settings or move it to Can Line 1 (not tooled for 473 mL, so only for 12 oz).
Close the stale open orders explicitly (short-close or recovery run) so schedule attainment reflects reality.

## Power BI build (the `.pbix` itself must be authored in Power BI Desktop)
Get Data → SQLite/Postgres (or the CSVs) → import the 6 views + a date table → paste `powerbi/measures.dax` → build 4 pages mirroring the web dashboard (Overview, Production Loss, Line & Shift, Orders). Use navy `#1F3A5F`, green `#2E7D32`, amber `#D99100`, red `#C62828`, light background; set the KPI cards' colour with the `KPI Colour` measure, and use drill-through from the Pareto to the event table.
