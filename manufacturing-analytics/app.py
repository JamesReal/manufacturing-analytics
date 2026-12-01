"""Manufacturing Performance Analytics - Streamlit app. Reads the SQL views in manufacturing.db."""
import re, sqlite3, subprocess, sys, pathlib
import pandas as pd, plotly.graph_objects as go, streamlit as st

ROOT = pathlib.Path(__file__).parent; DB = ROOT / "manufacturing.db"
NAVY, GREEN, AMBER, RED, BAR = "#1F3A5F", "#2E7D32", "#D99100", "#C62828", "#8AA5C6"
OEE_T, ATT_T, SCR_T, OTIF_T = .75, .95, .025, .90          # KPI targets
START = pd.Timestamp("2026-08-21")
st.set_page_config("Manufacturing Performance Analytics", "🏭", layout="wide")

@st.cache_data
def load():
    if not DB.exists(): subprocess.run([sys.executable, str(ROOT / "generate_data.py")], check=True)
    c = sqlite3.connect(DB)
    r = pd.read_sql("SELECT * FROM vw_run_facts", c, parse_dates=["run_date"])
    d = pd.read_sql("SELECT * FROM vw_downtime_facts", c, parse_dates=["run_date"])
    o = pd.read_sql("SELECT * FROM vw_order_performance", c)
    r["ideal_hl"] = r.run_min * r.ideal_hl_per_min                    # hL producible at standard speed
    o["end_date"] = START + pd.to_timedelta(o.last_day_idx, "D")
    return r, d, o

runs, dtf, orders = load()
div = lambda a, b: a / b if b else 0.0
def kpi(r):
    hl, ppt, run, ideal = r.total_hl.sum(), r.ppt_min.sum(), r.run_min.sum(), r.ideal_hl.sum()
    A, P, Q = div(run, ppt), min(1, div(hl, ideal)), div(r.good_hl.sum(), hl)
    return dict(hl=hl, good=r.good_hl.sum(), plan=r.planned_hl.sum(), att=div(hl, r.planned_hl.sum()), A=A, P=P, Q=Q,
                oee=A * P * Q, scrap=div(r.reject_hl.sum(), hl), spd=div(hl, run) * 60, sstd=div(ideal, run) * 60, n=len(r))
def rag(v, t, hi=True):
    x = div(v, t) if hi else (div(t, v) if v else 9); return "🟢" if x >= 1 else "🟡" if x >= .9 else "🔴"
def col(v, t, hi=True): return {"🟢": GREEN, "🟡": AMBER, "🔴": RED}[rag(v, t, hi)]
def tidy(f, h=320): f.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), template="plotly_white", legend=dict(orientation="h", y=-.25)); return f
def by(r, key): return pd.DataFrame([{key: k, **kpi(g)} for k, g in r.groupby(key)])

# ---------------- sidebar filters ----------------
st.sidebar.title("🏭 Plant Analytics")
page = st.sidebar.radio("Page", ["Executive Summary", "Operations Overview", "Production Loss", "Line & Shift", "Orders", "How It Works (Data Flow)"])
dmax, dmin = runs.run_date.max(), runs.run_date.min()
span = st.sidebar.selectbox("Date range", ["Last 14 days", "Last 30 days", "Last 90 days", "Custom"], 1)
if span == "Custom":
    x = st.sidebar.date_input("Dates", (dmax - pd.Timedelta(days=29), dmax), min_value=dmin, max_value=dmax)
    a, b = (pd.Timestamp(x[0]), pd.Timestamp(x[-1]))
else:
    n_ = int(span.split()[1]); a, b = dmax - pd.Timedelta(days=n_ - 1), dmax
a, b = max(a, dmin), b; n = (b - a).days + 1
lines = st.sidebar.multiselect("Line", sorted(runs.line_name.unique()), sorted(runs.line_name.unique()))
shifts = st.sidebar.multiselect("Shift", ["Day", "Evening", "Night"], ["Day", "Evening", "Night"])
skus = st.sidebar.multiselect("Product (SKU)", sorted(runs.sku.unique()), sorted(runs.sku.unique()))
st.sidebar.caption("Simulated data · 21 Aug–18 Nov 2026 · Orders ignore the shift filter (orders span shifts).")

dims = lambda d: d[d.line_name.isin(lines) & d.shift_name.isin(shifts) & d.sku.isin(skus)]
win = lambda d, s, e: d[(d.run_date >= s) & (d.run_date <= e)]
B, E = dims(runs), dims(dtf)
cur, ecur = win(B, a, b), win(E, a, b)
has_prior = a - pd.Timedelta(days=n) >= dmin
pri = win(B, a - pd.Timedelta(days=n), a - pd.Timedelta(days=1)) if has_prior else None
epri = win(E, a - pd.Timedelta(days=n), a - pd.Timedelta(days=1)) if has_prior else None
O = orders[orders.line_name.isin(lines) & orders.sku.isin(skus)]
ocur = O[(O.end_date >= a) & (O.end_date <= b)]
opri = O[(O.end_date >= a - pd.Timedelta(days=n)) & (O.end_date < a)] if has_prior else None
if cur.empty: st.warning("No production in this selection."); st.stop()
K = kpi(cur); KP = kpi(pri) if has_prior and len(pri) else None

# ---------------- live findings ----------------
def findings(r, e):
    out, un = [], e[e.category != "Planned"]; UT, U, F = un.duration_min.sum(), r.total_hl.sum(), kpi(r)
    if r.line_name.nunique() > 1 and UT:
        t = pd.DataFrame({"dt": un.groupby("line_name").duration_min.sum() / UT, "vol": r.groupby("line_name").total_hl.sum() / U}).fillna(0)
        x = (t.dt - t.vol).idxmax(); out.append((f"**{x}** accounts for {t.dt[x]:.0%} of unplanned downtime but only {t.vol[x]:.0%} of volume.", f"Prioritise maintenance on {x}; review its top fault codes."))
    if r.shift_name.nunique() > 1:
        s = by(r, "shift_name").assign(d=lambda t: t.scrap - F["scrap"]).sort_values("d").iloc[-1]
        out.append((f"**{s.shift_name}** shift scrap is {s.d*100:.1f} percentage points above the facility average ({F['scrap']:.1%}).", f"Audit {s.shift_name} fill-level / seam checks and shift handover."))
    g = [(k, kpi(x)["P"]) for k, x in r.groupby(["sku", "line_name"]) if len(x) >= 6]
    if g:
        (s_, l_), p_ = min(g, key=lambda z: z[1]); out.append((f"**{s_}** on **{l_}** runs at {p_:.0%} of its standard rate vs {F['P']:.0%} facility-wide.", f"Trial filler/foam settings for {s_}, or move it to a faster line."))
    co = e[e.category == "Changeover"]
    if len(co) and e.duration_min.sum():
        pc_ = e[e.reason == "Product changeover"].groupby("sku").duration_min.mean()
        out.append((f"Changeovers are **{co.duration_min.sum()/e.duration_min.sum():.0%}** of all lost hours; {pc_.idxmax()} averages {pc_.max():.0f} min per product changeover.", f"Apply SMED to {pc_.idxmax()} and sequence similar SKUs together."))
    bk = e[e.category == "Breakdown"]
    if len(bk):
        t3 = bk.groupby("reason").duration_min.sum().nlargest(3)
        out.append((f"{', '.join(t3.index)} cause **{t3.sum()/bk.duration_min.sum():.0%}** of breakdown minutes.", "Build spares kits and PM checklists for these failure types."))
    if (un.category == "Upstream").any():
        t = un.groupby("line_name").apply(lambda g: pd.Series({"s": div(g[g.category == "Upstream"].duration_min.sum(), g.duration_min.sum()), "h": g[g.category == "Upstream"].duration_min.sum() / 60}), include_groups=False)
        x = t.s.idxmax(); out.append((f"**{x}** loses {t.h[x]:.0f} h ({t.s[x]:.0%} of its unplanned downtime) waiting on the centrifuge or bright tanks, not on its own equipment.", "Align centrifuge/brewhouse schedule to packaging; fix a BBT release time per order."))
    return out


def banner(q, who):
    # Use Streamlit theme variables so the callout stays readable in both light and dark mode.
    st.markdown(
        f"""
        <div style="
            background: var(--secondary-background-color);
            color: var(--text-color);
            border-left: 4px solid {NAVY};
            padding: 10px 14px;
            border-radius: 4px;
            margin-bottom: 12px;
        ">
            <b>Question this page answers:</b> {q}<br>
            <span style="color: var(--text-color); opacity: 0.75;">Audience: {who}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

def actions(r, e, o):
    """Turns the data into a prioritised action list with an estimated recoverable volume (hL) for each action."""
    F = kpi(r); out = []
    spd = lambda g: kpi(g)["spd"] if len(g) else F["spd"]
    def add(name, ev, hl, effort, owner, when, assume): out.append({"Action": name, "Evidence": ev, "hl": hl, "Effort": effort, "Owner": owner, "When": when, "Assumption": assume})
    sj = e[e.reason == "Seamer jam"]
    if len(sj):
        L = sj.groupby("line_name").duration_min.sum().idxmax(); m = sj[sj.line_name == L]
        add(f"Fix recurring seamer jams on {L}", f"{len(m)} seamer jams cost {m.duration_min.sum()/60:.0f} h of production time", .5 * m.duration_min.sum() / 60 * spd(r[r.line_name == L]), "Medium", "Maintenance lead", "This week", "Jam time halves (new chucks/rollers, spares kit, tighter PM interval)")
    co = e[e.category == "Changeover"]
    if len(co):
        pcs = e[e.reason == "Product changeover"].groupby("sku").duration_min.mean()
        add("Cut changeover time (SMED), starting with the longest SKU", f"Changeovers = {co.duration_min.sum()/60:.0f} h; {pcs.idxmax()} averages {pcs.max():.0f} min each", .25 * co.duration_min.sum() / 60 * F["spd"], "Medium", "Production + Planning", "30 days", "Changeovers get 25% shorter (pre-staged parts, batching SKUs)")
    up = e[e.category == "Upstream"]
    if len(up):
        L = up.groupby("line_name").duration_min.sum().idxmax(); m = up[up.line_name == L]
        add(f"Stop {L} waiting on the centrifuge / bright tanks", f"{m.duration_min.sum()/60:.0f} h lost waiting on upstream process steps", .6 * m.duration_min.sum() / 60 * spd(r[r.line_name == L]), "Low", "Brewing + Planning", "2 weeks", "Waits drop 60% once centrifuge and packaging schedules are aligned")
    if r.shift_name.nunique() > 1:
        t = by(r, "shift_name").sort_values("scrap"); w, b = t.iloc[-1], t.iloc[0]
        add(f"Bring {w['shift_name']} shift scrap down to {b['shift_name']} shift level", f"{w['shift_name']} scrap {w['scrap']:.1%} vs {b['shift_name']} {b['scrap']:.1%}", max(0, w["scrap"] - b["scrap"]) * w["hl"], "Low", "Quality manager", "2 weeks", f"{w['shift_name']} matches {b['shift_name']} quality (seam and fill-level checks, handover)")
    g = [(k, kpi(x)) for k, x in r.groupby(["sku", "line_name"]) if len(x) >= 6]
    if g:
        (s_, l_), kk = min(g, key=lambda z: z[1]["P"]); x = r[(r.sku == s_) & (r.line_name == l_)]
        add(f"Re-baseline {s_} running speed on {l_}", f"Runs at {kk['P']:.0%} of standard speed vs {F['P']:.0%} plant-wide", max(0, F["P"] - kk["P"]) * x.ideal_hl.sum(), "Medium", "Process engineer", "30 days", "Speed rises to the plant average (filler/foam settings)")
    od = o[o.schedule_status == "Open overdue"]
    if len(od): add("Close or recover stale open orders", f"{len(od)} open orders under 70% of plan; oldest {od.days_overdue.max():.0f} days overdue", None, "Low", "Planning", "This week", "Each order is short-closed or given a recovery run")
    return sorted(out, key=lambda a: -(a["hl"] or 0))

DERIVE = {
"overview": """**Production** = Σ units × pack volume (hL) from `vw_run_facts`, for the date range, lines, shifts and products selected.
**Plan** = per run: 480 min × standard rate × **78 % planning OEE**. **Attainment** = production ÷ plan.
**OEE** = Availability × Performance × Quality, calculated on *summed* minutes and hL (never an average of percentages).
**Schedule attainment** = orders finished on time and in full ÷ orders due (`vw_order_performance`). **Downtime hours** = Σ `downtime_events.duration_min` ÷ 60.
**Scrap** = rejected hL ÷ total hL. **Prior period** = the same number of days immediately before the selection. Targets (OEE 75 %, attainment 95 %, scrap ≤ 2.5 %, schedule 90 %) are assumptions set for this simulated plant.""",
"loss": """**Pareto**: reasons ranked by total downtime hours; the line is the running % of all lost hours. **Categories**: Planned (CIP, PM) · Changeover · Breakdown · Upstream (centrifuge, bright tanks, CO2) · Material · Minor stop.
**MTBF** = running hours ÷ breakdowns. **MTTR** = breakdown minutes ÷ breakdowns. **Capacity lost** converts three losses to equivalent production hours: *stops* = planned time − run time; *speed* = run time − (hL ÷ standard hL/min); *quality* = (rejected + reworked hL) ÷ standard hL/min.
**Equipment** comes from joining each downtime event to the `assets` table.""",
"line": """Each heatmap cell is OEE for that line/shift (or week/shift), computed on summed values. **Speed** = hL produced ÷ run time × 60 (hL/h while running); **standard** = what the same runs would make at standard rate.
**SKU performance** = hL ÷ (run time × standard hL/min), capped at 100 %. **Avg changeover** = mean minutes of 'Product changeover' events that led into that SKU.""",
"orders": """Status is decided in `vw_order_performance`: **Open overdue** = ERP status Open (produced < 70 % of plan) · **Short-closed** = closed with < 90 % of plan · **Complete late** = ≥ 90 % of plan but finished > 2 h after planned end · **Complete on time** = otherwise.
**Variance** = actual − planned quantity (hL and %). **Days overdue** = days since planned end for open orders, or hours late ÷ 24 for late ones."""}
def derive(k):
    with st.expander("🔎 How these numbers are derived"): st.markdown(DERIVE[k])

# ================= PAGE 1 =================
if page == "Executive Summary":
    st.title("Executive Summary"); banner("Are we meeting our production goals, what is the biggest gap, who or what is responsible, and what should we do first?", "CEO, plant manager, operations leadership")
    st.caption(f"Period: {a:%d %b} – {b:%d %b %Y} ({n} days) · Lines: {', '.join(lines)} · All figures are calculated from the SQL views, using the filters in the sidebar.")
    acts = actions(cur, ecur, ocur); gap = K["plan"] - K["hl"]
    ok_att, ok_oee = K["att"] >= ATT_T, K["oee"] >= OEE_T
    v, vc = ("ON TRACK", GREEN) if ok_att and ok_oee else ("AT RISK", AMBER) if K["att"] >= ATT_T * .9 else ("UNDERPERFORMING", RED)
    st.markdown(
        f"""
        <div style="
            background: var(--secondary-background-color);
            color: var(--text-color);
            border: 1px solid var(--secondary-background-color);
            border-left: 8px solid {vc};
            padding: 16px 20px;
            border-radius: 6px;
        ">
            <span style="font-size:13px; opacity:0.75;">VERDICT</span><br>
            <span style="font-size:28px;font-weight:700;color:{vc}">{v}</span><br>
            We packaged <b>{K['hl']:,.0f} hL</b>, which is <b>{K['att']:.1%}</b> of plan
            ({'short by' if gap > 0 else 'ahead by'} <b>{abs(gap):,.0f} hL</b>).
            OEE is <b>{K['oee']:.1%}</b> against a {OEE_T:.0%} target.
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.subheader("The 30-second answer")
    av = (cur.ppt_min - cur.run_min).sum() / 60; pf = (cur.run_min - cur.total_hl / cur.ideal_hl_per_min).clip(lower=0).sum() / 60; ql = ((cur.total_hl - cur.good_hl) / cur.ideal_hl_per_min).sum() / 60
    big = max([("Availability (the line was stopped)", av), ("Performance (the line ran slowly)", pf), ("Quality (rejects and rework)", ql)], key=lambda z: z[1])
    F_ = findings(cur, ecur)
    st.markdown(f"""1. **Are we meeting goals?** {'Yes' if ok_att and ok_oee else 'No'}. Attainment is {K['att']:.1%} (target {ATT_T:.0%}) and OEE is {K['oee']:.1%} (target {OEE_T:.0%}).
2. **Biggest gap:** {big[0]}, worth about **{big[1]:,.0f} equivalent production hours** in this period. The three OEE factors are Availability {K['A']:.0%}, Performance {K['P']:.0%}, Quality {K['Q']:.0%}.
3. **Who or where:** {F_[0][0] if F_ else 'n/a'}
4. **Likely cause:** {F_[3][0] if len(F_) > 3 else 'n/a'}
5. **Do first:** {acts[0]['Action'] if acts else 'n/a'}.""")
    st.subheader("Recommended action plan")
    st.caption("Ranked by estimated recoverable volume. Estimates are planning figures based on the stated assumption, not guarantees. Open the Methodology page to see the evidence behind each one.")
    if acts:
        T = pd.DataFrame(acts); T.insert(0, "Priority", range(1, len(T) + 1)); T["Recoverable hL"] = T.hl
        st.dataframe(T[["Priority", "Action", "Evidence", "Recoverable hL", "Effort", "Owner", "When", "Assumption"]].style.format({"Recoverable hL": "{:,.0f}"}, na_rep="n/a (schedule fix)"), hide_index=True, width="stretch")
        tot = T.hl.fillna(0).sum()
        for c, (l_, v_, h_) in zip(st.columns(3), [("Shortfall to plan", f"{max(gap, 0):,.0f} hL", "Plan minus actual output in this period"), ("Recoverable if actions land", f"{tot:,.0f} hL", "Sum of the estimates above (some overlap, so treat as an upper bound)"), ("Share of shortfall closed", f"{div(tot, gap):.0%}" if gap > 0 else "n/a", "Recoverable ÷ shortfall")]): c.metric(l_, v_, help=h_, border=True)
        f = go.Figure(go.Bar(x=T.hl.fillna(0), y=T.Action, orientation="h", marker_color=NAVY)); f.update_layout(title="Estimated recoverable volume by action (hL)", yaxis=dict(autorange="reversed"))
        st.plotly_chart(tidy(f, 340), width="stretch")
    st.subheader("Where to go next")
    st.markdown("- **Operations Overview**: KPI scorecard, trends and live findings.\n- **Production Loss**: drill from category to reason to individual events.\n- **Line & Shift**: which line, shift or product is responsible.\n- **Orders**: which orders are late or short.\n- **How It Works**: where the data comes from and how every number is calculated.")

elif page == "Operations Overview":
    st.title("Operations Overview"); banner("How is the plant performing today, and is it healthy?", "Plant manager, operations manager"); st.caption(f"{a:%d %b} – {b:%d %b %Y} · compared with the previous {n} days" if has_prior else f"{a:%d %b} – {b:%d %b %Y} · no prior period available")
    sa = div((ocur.schedule_status == "Complete on time").sum(), len(ocur)); od_ = int((ocur.schedule_status == "Open overdue").sum())
    psa = div((opri.schedule_status == 'Complete on time').sum(), len(opri)) if has_prior and len(opri) else None
    dh = ecur.duration_min.sum() / 60; ph = epri.duration_min.sum() / 60 if has_prior else None
    pp = lambda c, p: f"{(c-p)*100:+.1f} pp" if p is not None else None
    cards = [("Total production", f"{K['hl']:,.0f} hL", f"{K['hl']-KP['hl']:+,.0f} hL" if KP else None, "normal", "Total hL packaged"),
      ("Good volume", f"{K['good']:,.0f} hL", f"{K['good']-KP['good']:+,.0f} hL" if KP else None, "normal", f"First-pass yield {K['Q']:.1%}"),
      (f"{rag(K['att'],ATT_T)} Production attainment", f"{K['att']:.1%}", pp(K['att'], KP and KP['att']), "normal", f"Target {ATT_T:.0%}. Actual hL ÷ planned hL"),
      (f"{rag(sa,OTIF_T)} Schedule attainment", f"{sa:.1%}", pp(sa, psa), "normal", f"Target {OTIF_T:.0%}. On-time-in-full orders ÷ {len(ocur)} orders due"),
      (f"{rag(K['oee'],OEE_T)} OEE", f"{K['oee']:.1%}", pp(K['oee'], KP and KP['oee']), "normal", f"Target {OEE_T:.0%}. A {K['A']:.0%} × P {K['P']:.0%} × Q {K['Q']:.0%}"),
      ("Downtime hours", f"{dh:,.0f} h", f"{dh-ph:+,.0f} h" if ph is not None else None, "inverse", "All stops incl. planned CIP/PM"),
      (f"{rag(K['scrap'],SCR_T,False)} Scrap rate", f"{K['scrap']:.2%}", pp(K['scrap'], KP and KP['scrap']), "inverse", f"Target ≤ {SCR_T:.1%}. Rejected hL ÷ total hL"),
      (f"{'🟢' if od_==0 else '🟡' if od_<=3 else '🔴'} Orders overdue", f"{od_}", None, "off", "Open orders produced <70% of plan")]
    st.subheader("1 · Headline scorecard"); st.caption("🟢 at or above target · 🟡 within 10% of target · 🔴 more than 10% short. Arrows show the change versus the previous period of the same length. Hover a card's ⓘ for its definition.")
    for row in (cards[:4], cards[4:]):
        for c, (l, v, dl, dc, h) in zip(st.columns(4), row): c.metric(l, v, dl, delta_color=dc, help=h, border=True)
    st.subheader("2 · What the data says is going wrong"); st.caption("Each finding is calculated live from the filtered data, with the action it points to.")
    for t, act in findings(cur, ecur): st.markdown(f"- {t}  \n  <span style='color:#6b7686'>→ {act}</span>", unsafe_allow_html=True)
    st.subheader("3 · What to do next"); st.caption("Top actions by estimated recoverable volume. The full plan is on the Executive Summary page.")
    for x in actions(cur, ecur, ocur)[:3]: st.markdown(f"- **{x['Action']}** · {x['Evidence']} · owner: {x['Owner']} · {x['When'].lower()}" + (f" · ~{x['hl']:,.0f} hL recoverable" if x["hl"] else ""))
    st.subheader("4 · Trends: are we on track?"); st.caption("Left: daily output against plan (the gap between the lines is lost volume). Right: OEE smoothed over 7 days, against the 75% target.")
    c1, c2 = st.columns(2)
    d = cur.groupby("run_date")[["total_hl", "planned_hl"]].sum().reset_index()
    f = go.Figure([go.Scatter(x=d.run_date, y=d.planned_hl, name="Plan", line=dict(color=BAR, dash="dash")), go.Scatter(x=d.run_date, y=d.total_hl, name="Actual", line=dict(color=NAVY))])
    c1.plotly_chart(tidy(f.update_layout(title="Daily production vs plan (hL)")), width='stretch')
    full = B.groupby("run_date")[["ppt_min", "run_min", "total_hl", "good_hl", "ideal_hl"]].sum().reindex(pd.date_range(dmin, dmax), fill_value=0).rolling(7).sum().dropna()
    roll = (full.run_min / full.ppt_min) * (full.total_hl / full.ideal_hl).clip(upper=1) * (full.good_hl / full.total_hl); roll = roll[(roll.index >= a)]
    f = go.Figure([go.Scatter(x=roll.index, y=roll, name="OEE 7-day", line=dict(color=NAVY, width=3))]).add_hline(y=OEE_T, line_dash="dot", line_color=AMBER, annotation_text="target")
    c2.plotly_chart(tidy(f.update_layout(title="OEE trend (rolling 7 days)", yaxis_tickformat=".0%")), width='stretch')
    st.subheader("5 · Where is performance different?"); st.caption("Green/amber/red bars use the same target rules as the scorecard. The right chart shows where lost hours sit along the process, from the centrifuge to the packaging line.")
    c3, c4, c5 = st.columns(3)
    t = by(cur, "line_name"); c3.plotly_chart(tidy(go.Figure(go.Bar(x=t.line_name, y=t.oee, marker_color=[col(v, OEE_T) for v in t.oee], text=[f"{v:.1%}" for v in t.oee])).update_layout(title="OEE by line", yaxis_tickformat=".0%")), width='stretch')
    t = by(cur, "shift_name"); c4.plotly_chart(tidy(go.Figure(go.Bar(x=t.shift_name, y=t.att, marker_color=[col(v, ATT_T) for v in t.att], text=[f"{v:.1%}" for v in t.att])).update_layout(title="Attainment by shift", yaxis_tickformat=".0%")), width='stretch')
    g = ecur.assign(grp=ecur.category.where(ecur.category != "Changeover", "Changeover").map(lambda x: x)).copy(); g["grp"] = [("Changeovers" if c == "Changeover" else ar) for c, ar in zip(g.category, g.area)]
    t = g.groupby("grp").duration_min.sum().div(60).sort_values()
    c5.plotly_chart(tidy(go.Figure(go.Bar(x=t, y=t.index, orientation="h", marker_color=BAR)).update_layout(title="Where lost time sits (h)")), width='stretch')
    t = by(cur, "line_name").merge((ecur.groupby("line_name").duration_min.sum() / 60).rename("Downtime h").reset_index(), on="line_name")
    st.dataframe(t.rename(columns={"line_name": "Line", "oee": "OEE", "scrap": "Scrap", "att": "Attainment", "hl": "hL"})[["Line", "hL", "Attainment", "OEE", "Scrap", "Downtime h"]].style.format({"hL": "{:,.0f}", "Attainment": "{:.1%}", "OEE": "{:.1%}", "Scrap": "{:.2%}", "Downtime h": "{:.0f}"}), hide_index=True, width='stretch')
    derive("overview")

# ================= PAGE 2 =================
elif page == "Production Loss":
    st.title("Production Loss Analysis"); banner("Where are we losing capacity, and which losses are worth fixing first?", "Operations manager, maintenance, planning")
    bk = ecur[ecur.category == "Breakdown"]; nb = len(bk); runh = cur.run_min.sum() / 60
    for c, (l, v) in zip(st.columns(4), [("Breakdowns", f"{nb}"), ("MTBF", f"{div(runh, nb):.1f} h"), ("MTTR", f"{div(bk.duration_min.sum(), nb):.0f} min"), ("Planned downtime", f"{ecur[ecur.category=='Planned'].duration_min.sum()/60:.0f} h")]): c.metric(l, v, border=True)
    st.subheader("1 · Where is production time lost? (Pareto)"); st.caption("A few reasons usually cause most of the loss. Red bars are the top 3 reasons; the line is the running share of all lost hours. Use the dropdown to drill into one category, then into one reason below.")
    cat = st.selectbox("Drill down: category", ["All"] + sorted(ecur.category.unique()))
    sub = ecur if cat == "All" else ecur[ecur.category == cat]
    p = sub.groupby("reason").duration_min.sum().div(60).sort_values(ascending=False)
    f = go.Figure([go.Bar(x=p.index, y=p, marker_color=[RED if i < 3 else BAR for i in range(len(p))], name="Hours"),
                   go.Scatter(x=p.index, y=p.cumsum() / p.sum(), yaxis="y2", name="Cumulative %", line=dict(color=NAVY))])
    f.update_layout(title=f"Downtime Pareto by reason ({cat})", yaxis2=dict(overlaying="y", side="right", tickformat=".0%", range=[0, 1.05]))
    st.plotly_chart(tidy(f, 380), width='stretch')
    st.subheader("2 · Which lines and which equipment?"); st.caption("Left: downtime hours by line, split by category. Right: the equipment responsible for the most unplanned downtime, so maintenance knows where to look.")
    c1, c2 = st.columns(2)
    t = sub.groupby(["line_name", "category"]).duration_min.sum().div(60).reset_index()
    c1.plotly_chart(tidy(go.Figure([go.Bar(x=g.line_name, y=g.duration_min, name=k) for k, g in t.groupby("category")]).update_layout(barmode="stack", title="Downtime hours by line and category")), width='stretch')
    t = ecur[ecur.category != "Planned"].groupby("asset_name").duration_min.sum().div(60).nlargest(8).sort_values()
    c2.plotly_chart(tidy(go.Figure(go.Bar(x=t, y=t.index, orientation="h", marker_color=NAVY)).update_layout(title="Unplanned downtime by equipment (h)")), width='stretch')
    st.subheader("3 · When does it happen, and what kind of loss is it?"); st.caption("Left: daily downtime, to spot bad days. Right: all lost capacity converted to equivalent production hours: stops (availability), slow running (performance) and rejects (quality).")
    c3, c4 = st.columns(2)
    t = sub.groupby("run_date").duration_min.sum().div(60); c3.plotly_chart(tidy(go.Figure(go.Scatter(x=t.index, y=t, line=dict(color=RED))).update_layout(title="Daily downtime hours")), width='stretch')
    ph = cur.assign(av=(cur.ppt_min - cur.run_min) / 60, pf=(cur.run_min - cur.total_hl / cur.ideal_hl_per_min).clip(lower=0) / 60, ql=(cur.total_hl - cur.good_hl) / cur.ideal_hl_per_min / 60)
    s = ph[["av", "pf", "ql"]].sum(); c4.plotly_chart(tidy(go.Figure(go.Bar(x=["Availability (stops)", "Performance (speed)", "Quality (rejects+rework)"], y=s.values, marker_color=[NAVY, AMBER, RED])).update_layout(title="Capacity lost, in equivalent production hours")), width='stretch')
    st.subheader("4 · Event-level evidence (drill-down)"); st.caption("Pick a reason to see the individual stop events behind it: when, which line and shift, which SKU, which equipment, and for how long.")
    reason = st.selectbox("Drill down: reason → events", ["All"] + list(p.index)); ev = sub if reason == "All" else sub[sub.reason == reason]
    st.dataframe(ev.sort_values("duration_min", ascending=False)[["run_date", "line_name", "shift_name", "sku", "asset_name", "reason", "category", "duration_min"]].head(200), hide_index=True, width='stretch')
    derive("loss")

# ================= PAGE 3 =================
elif page == "Line & Shift":
    st.title("Line & Shift Performance"); banner("Where is performance different, and is it a line, a shift or a product problem?", "Operations manager, shift supervisors, process engineers")
    st.subheader("1 · Heatmaps: where is OEE low?"); st.caption("Each cell is OEE for that combination. Green is 65% or higher, amber is around 55–65%, red is below. Look for a dark red row or column: that points to a line, shift or week.")
    def heat(piv, title):
        f = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=piv.index.astype(str), zmin=.5, zmax=.85, colorscale=[[0, RED], [.5, AMBER], [1, GREEN]], text=[[f"{v:.0%}" if v == v else "" for v in r] for r in piv.values], texttemplate="%{text}"))
        return tidy(f.update_layout(title=title), 320)
    rows = [{"line": k[0], "shift": k[1], "oee": kpi(g)["oee"]} for k, g in cur.groupby(["line_name", "shift_name"])]
    c1, c2 = st.columns(2)
    c1.plotly_chart(heat(pd.DataFrame(rows).pivot(index="line", columns="shift", values="oee"), "OEE: line × shift"), width='stretch')
    wk = cur.assign(week=cur.run_date.dt.to_period("W-SUN").dt.start_time.dt.strftime("%d %b"), wd=cur.run_date.dt.to_period("W-SUN").dt.start_time)
    rows = [{"week": k[0], "shift": k[1], "oee": kpi(g)["oee"], "wd": k[0]} for k, g in wk.groupby(["wd", "shift_name"])]
    pv = pd.DataFrame(rows).pivot(index="week", columns="shift", values="oee"); c2.plotly_chart(heat(pv.sort_index(), "OEE: week × shift"), width='stretch')
    st.subheader("2 · Speed and quality compared"); st.caption("Left: how fast each line really runs against its standard speed (a big gap means slow running, not stops). Right: scrap rate by shift against the 2.5% target.")
    c3, c4 = st.columns(2); t = by(cur, "line_name")
    c3.plotly_chart(tidy(go.Figure([go.Bar(x=t.line_name, y=t.sstd, name="Standard", marker_color=BAR), go.Bar(x=t.line_name, y=t.spd, name="Actual", marker_color=NAVY)]).update_layout(barmode="group", title="Actual vs standard speed (hL/h while running)")), width='stretch')
    t = by(cur, "shift_name"); c4.plotly_chart(tidy(go.Figure(go.Bar(x=t.shift_name, y=t.scrap, marker_color=[col(v, SCR_T, False) for v in t.scrap], text=[f"{v:.2%}" for v in t.scrap])).update_layout(title="Scrap rate by shift", yaxis_tickformat=".1%")), width='stretch')
    t = by(cur, "sku").set_index("sku"); co = ecur[ecur.reason == "Product changeover"].groupby("sku").duration_min.mean()
    t["Avg changeover (min)"] = co; t = t.sort_values("P")[["n", "hl", "P", "scrap", "Avg changeover (min)"]]
    st.subheader("3 · Which products drag performance down?"); st.caption("Worst performers first. Performance below ~85% suggests a speed problem for that SKU; a long average changeover suggests a flush or setup problem.")
    st.dataframe(t.rename(columns={"n": "Runs", "hl": "hL", "P": "Performance", "scrap": "Scrap"}).style.format({"hL": "{:,.0f}", "Performance": "{:.0%}", "Scrap": "{:.2%}", "Avg changeover (min)": "{:.0f}"}).map(lambda v: f"color:{col(v, .9)};font-weight:600", subset=["Performance"]), width='stretch')
    derive("line")

# ================= PAGE 4 =================
elif page == "Orders":
    st.title("Production & Order Performance"); banner("Are we meeting the production plan, and which orders are late or short?", "Planning, plant manager, customer service")
    sa = div((ocur.schedule_status == "Complete on time").sum(), len(ocur))
    for c, (l, v) in zip(st.columns(4), [("Orders due", f"{len(ocur)}"), (f"{rag(sa,OTIF_T)} On-time-in-full", f"{sa:.1%}"), ("Open overdue", f"{(ocur.schedule_status=='Open overdue').sum()}"), ("Net variance", f"{ocur.actual_hl.sum()-ocur.planned_hl.sum():+,.0f} hL")]): c.metric(l, v, border=True)
    st.subheader("1 · Are we meeting the plan?"); st.caption("Left: how many orders finished on time, late, short or are still open. Right: how far orders landed from their planned quantity (left of zero = short).")
    c1, c2 = st.columns(2)
    cnt = ocur.schedule_status.value_counts(); cmap = {"Complete on time": GREEN, "Complete late": AMBER, "Short-closed": AMBER, "Open overdue": RED}
    c1.plotly_chart(tidy(go.Figure(go.Bar(x=cnt.index, y=cnt, marker_color=[cmap[k] for k in cnt.index])).update_layout(title="Order completion status")), width='stretch')
    c2.plotly_chart(tidy(go.Figure(go.Histogram(x=ocur.variance_pct, nbinsx=25, marker_color=NAVY)).update_layout(title="Quantity variance vs plan (%)")), width='stretch')
    st.subheader("2 · Order detail, worst first"); st.caption("On time = at least 90% of plan and finished within 2 h of planned end. Late = at least 90% but later. Short = closed under 90%. Overdue = still open with under 70% produced.")
    sf = st.multiselect("Status", list(cmap), list(cmap)); t = ocur[ocur.schedule_status.isin(sf)].sort_values("variance_pct")
    t = t.assign(variance_hl=t.actual_hl - t.planned_hl)[["order_id", "sku", "line_name", "priority", "planned_hl", "actual_hl", "variance_hl", "variance_pct", "hours_late", "days_overdue", "schedule_status"]]
    st.caption("Sorted worst first. Click any column header to re-sort.")
    st.dataframe(t.style.map(lambda v: f"color:{cmap.get(v, 'inherit')};font-weight:600", subset=["schedule_status"]).map(lambda v: f"color:{RED if v < 0 else GREEN}", subset=["variance_hl"]).format({"planned_hl": "{:,.0f}", "actual_hl": "{:,.0f}", "variance_hl": "{:+,.0f}", "variance_pct": "{:+.1f}%"}), hide_index=True, width='stretch', height=480)
    derive("orders")

# ================= PAGE 5 =================
else:
    st.title("How It Works: Data Flow & Methodology"); banner("Where does every number come from, and can I trust it?", "Anyone reviewing the analysis: executives, analysts, auditors")
    st.subheader("1 · The business problem")
    st.markdown("A craft beverage plant has enough scheduled hours but keeps missing plan. Beer flows from fermenters through a **centrifuge** into **bright tanks**, then to **Can Line 1**, **Can Line 2** or the **Keg Line**. The question: *where is capacity being lost, and what should operations fix first?*")
    st.subheader("2 · Data flow, from plant events to decisions")
    st.graphviz_chart("""digraph G { rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#FFFFFF", color="#1F3A5F", fontname="Helvetica", fontsize=11]; edge [color="#6b7686"];
      A [label="1. Plant events\\n(simulated: runs, stops,\\nrejects, orders)\\ngenerate_data.py"]; B [label="2. SQLite database\\n10 raw tables\\nsql/schema.sql"]; C [label="3. SQL views\\n6 analytical views\\nsql/views.sql"]; D [label="4. This app\\nfilters + KPI formulas\\napp.py"]; E [label="5. Decisions\\nscorecard, findings,\\naction plan"];
      A -> B [label=" validated"]; B -> C [label=" joins, CASE,\\n window functions"]; C -> D [label=" cached load"]; D -> E; }""")
    st.markdown("""| Step | What happens | Where to look |
|---|---|---|
| 1. Simulate | A seeded generator creates 90 days of runs, stops, rejects and orders, with deliberate patterns (a failing seamer, a weak night shift, a slow SKU). | `generate_data.py` |
| 2. Validate | Five rules are asserted: stops stay inside the run; good + rejects + rework = total; run quantity = quality total; no line runs two orders at once; downtime ≤ shift length. | `generate_data.py` |
| 3. Store | Ten tables (orders, runs, lines, products, rates, downtime, quality, shifts, assets, batches). | `sql/schema.sql` |
| 4. Transform | SQL views join tables and compute minutes, hL, OEE parts, order status and Pareto ranks. | `sql/views.sql` |
| 5. Analyse | This app reads the views, applies your sidebar filters, calculates KPIs on summed values and renders charts. | `app.py` |
| 6. Decide | Findings and the action plan are calculated from the filtered data, not typed in. | Executive Summary |""")
    st.subheader("3 · Lineage: which page uses which data")
    st.table(pd.DataFrame({"Page": ["Executive Summary", "Operations Overview", "Production Loss", "Line & Shift", "Orders"], "SQL views used": ["vw_run_facts, vw_downtime_facts, vw_order_performance", "vw_run_facts, vw_downtime_facts, vw_order_performance", "vw_downtime_facts, vw_run_facts", "vw_run_facts, vw_downtime_facts", "vw_order_performance"], "Raw tables behind them": ["all 10", "runs, orders, quality, downtime, rates, products, assets", "downtime_events, assets, production_runs", "production_runs, quality_records, sku_line_rates, shifts", "production_orders, production_runs, quality_records"]}).set_index("Page"))
    st.subheader("4 · Worked example: OEE for your current selection")
    ppt, run, hl, ideal, good = cur.ppt_min.sum(), cur.run_min.sum(), cur.total_hl.sum(), cur.ideal_hl.sum(), cur.good_hl.sum()
    st.markdown(f"""| Step | Calculation | Result |
|---|---|---|
| Planned production time | scheduled shift minutes minus planned CIP/PM | **{ppt:,.0f} min** |
| Run time | planned time minus unplanned stops (changeovers, breakdowns, waits, minor stops) | **{run:,.0f} min** |
| **Availability** | {run:,.0f} ÷ {ppt:,.0f} | **{div(run, ppt):.1%}** |
| Output at standard speed | run time × standard hL/min, summed per run | {ideal:,.0f} hL |
| Actual output | units × pack volume | {hl:,.0f} hL |
| **Performance** | {hl:,.0f} ÷ {ideal:,.0f}, capped at 100% | **{min(1, div(hl, ideal)):.1%}** |
| Good output | actual minus rejects minus rework | {good:,.0f} hL |
| **Quality** | {good:,.0f} ÷ {hl:,.0f} | **{div(good, hl):.1%}** |
| **OEE** | Availability × Performance × Quality | **{K['oee']:.1%}** |""")
    st.subheader("5 · Assumptions and limits (please read)")
    st.markdown("- The data is **simulated**; the patterns were planted so the analysis has something real to find, but the numbers are not from a real plant.\n- Plan = 78% of ideal output and the KPI targets (OEE 75%, attainment 95%, scrap 2.5%, schedule 90%) are assumptions.\n- Minor stops are logged as one aggregated event per run, so event counts understate real micro-stops.\n- Recoverable-volume estimates use the stated improvement assumption per action; they are for prioritising, not forecasting.\n- Orders are shown for the date window and ignore the shift filter, because an order spans several shifts.")
    st.subheader("6 · Reference")
    with st.expander("Data dictionary (every field and calculation)"): st.markdown((ROOT / "docs" / "data_dictionary.md").read_text())
    with st.expander("sql/views.sql"): st.code((ROOT / "sql" / "views.sql").read_text(), "sql")
    with st.expander("sql/analysis_queries.sql"): st.code((ROOT / "sql" / "analysis_queries.sql").read_text(), "sql")
    st.subheader("7 · Run your own query (read-only)")
    q = st.text_area("SQL", "SELECT line_name, shift_name, ROUND(oee,3) AS oee, ROUND(scrap,4) AS scrap FROM vw_line_shift_oee ORDER BY oee;", height=110)
    if st.button("Run"):
        if not re.match(r"\s*(select|with)\b", q, re.I) or ";" in q.strip().rstrip(";"): st.error("Single SELECT / WITH statements only.")
        else:
            try: st.dataframe(pd.read_sql(q, sqlite3.connect(f"file:{DB}?mode=ro", uri=True)), width="stretch")
            except Exception as ex: st.error(str(ex))
