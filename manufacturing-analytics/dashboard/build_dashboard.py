"""Reads the SQL views, injects the result as JSON into the dashboard template, and patches the template for beverage logic."""
import sqlite3,json,re,os
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));db=sqlite3.connect(R+'/manufacturing.db');q=lambda s:db.execute(s).fetchall();r=lambda v:round(v,5)
runs=[dict(id=a,o=b,line=c,sh=d,d=e,sku=f,rate=r(g),ppt=h,dt=i,run=j,u=r(k),g=r(l),j=r(m),w=r(n),pl=r(o)) for a,b,c,d,e,f,g,h,i,j,k,l,m,n,o in q("SELECT run_id,order_id,line_name,shift_name,day_idx,sku,ideal_hl_per_min,ppt_min,unplanned_min,run_min,total_hl,good_hl,reject_hl,rework_hl,planned_hl FROM vw_run_facts")]
ev=[dict(run=a,d=b,line=c,sh=d,sku=e,cat=f,reason=g,m=h,a=i,ar=j) for a,b,c,d,e,f,g,h,i,j in q("SELECT run_id,day_idx,line_name,shift_name,sku,category,reason,duration_min,asset_name,area FROM vw_downtime_facts")]
SM={'Complete on time':'On time','Complete late':'Late','Short-closed':'Short','Open overdue':'Overdue'}
ords=[dict(id=a,sku=b,line=c,pri=d,pl=r(e),u=r(f),end=g,n=h,st=SM[i],ld=j) for a,b,c,d,e,f,g,h,i,j in q("SELECT order_id,sku,line_name,priority,planned_hl,actual_hl,last_day_idx,n_runs,schedule_status,days_overdue FROM vw_order_performance")]
D=dict(runs=runs,ev=ev,ords=ords,lines=[x[0] for x in q("SELECT line_name FROM production_lines")],shifts=[x[0] for x in q("SELECT shift_name FROM shifts ORDER BY shift_id")],skus=[x[0] for x in q("SELECT sku FROM products ORDER BY sku")])
s=open(R+'/dashboard/template.html').read()
def rep(a,b):
    global s;assert a in s,a;s=s.replace(a,b)
s=re.sub(r"const rng=.*?// ---- helpers ----",lambda m:"const D=__DATA__;const runs=D.runs,ev=D.ev,ords=D.ords,L=D.lines.map(n=>({n})),S=D.shifts,SK=D.skus;const DS=d=>new Date(Date.UTC(2026,7,21+d)).toISOString().slice(5,10);\n// ---- helpers ----",s,flags=re.S)
rep('Planned maintenance','Planned')
rep("'units',  'var(--nv)'","'hectolitres (hL) packaged','var(--nv)'");rep("kc('Good units'","kc('Good hL'")
rep('fmt(x.spd)} / ${fmt(x.std)}','fmt(x.spd*60)} / ${fmt(x.std*60)}');rep('(units/min while running)','(hL/h while running)');rep(",400,v=>fmt(v)+' u/h')",",80,v=>fmt(v)+' hL/h')")
rep("th('pl','Planned qty')","th('pl','Planned (hL)')");rep("th('u','Actual qty')","th('u','Actual (hL)')");rep('actual − planned units','actual − planned hL')
rep('day ${sers[0].x0}</text>','${DS(sers[0].x0)}</text>');rep('day ${sers[0].x0+n-1}</text>','${DS(sers[0].x0+n-1)}</text>')
rep('<tr><td>${e.d}</td>','<tr><td>${DS(e.d)}</td>');rep('<th>Reason</th><th>Minutes</th></tr>${bk.sort','<th>Reason</th><th>Asset</th><th>Minutes</th></tr>${bk.sort')
rep('<td class="tl">${e.reason}</td><td>${e.m}</td>','<td class="tl">${e.reason}</td><td class="tl">${e.a}</td><td>${e.m}</td>')
rep("Late:'var(--a)',Overdue","Late:'var(--a)',Short:'var(--a)',Overdue");rep("['All','On time','Late','Overdue']","['All','On time','Late','Short','Overdue']");rep("'shortfall > 10%'","'open, produced <70%'")
rep('grid-template-columns:90px 1fr 70px','grid-template-columns:120px 1fr 70px')
rep('Simulated beverage plant · 3 lines · 12 SKUs · 3 shifts · 90 days · ','Simulated craft beverage plant · Centrifuge → bright tanks → 2 can lines + keg line · ${SK.length} SKUs · 3 shifts · 21 Aug–18 Nov 2026 · ')
rep('<div class="c"><h3>Daily downtime hours</h3>','''<div class="c"><h3>Unplanned downtime by equipment (top 8)</h3>${(()=>{const q=Object.entries(grp(evs.filter(e=>e.cat!='Planned'),e=>e.a)).map(([k,x])=>({l:k,v:sum(x,e=>e.m)/60})).sort((p,q)=>q.v-p.v).slice(0,8);return bars(q,q[0]?q[0].v:1,v=>v.toFixed(0)+' h')})()}</div><div class="c"><h3>Daily downtime hours</h3>''')
rep('<div class="c"><h3>Downtime & scrap by line</h3>','''<div class="c"><h3>Where lost time sits along the process</h3>${(()=>{const q=Object.entries(grp(evs,e=>e.cat=='Changeover'?'Changeovers':e.ar)).map(([k,x])=>({l:k,v:sum(x,e=>e.m)/60})).sort((p,q)=>q.v-p.v);return bars(q,q[0]?q[0].v:1,v=>v.toFixed(0)+' h')})()}<p class="n">Centrifuge / Cellar (bright tanks) = upstream starvation; Packaging = line equipment; Utilities = CIP, CO2.</p></div><div class="c"><h3>Downtime & scrap by line</h3>''')
rep(' return o}','''  const up=un.filter(e=>e.cat=='Upstream');if(up.length){const x=Object.entries(grp(un,e=>e.line)).map(([k,a])=>({k,h:sum(a.filter(e=>e.cat=='Upstream'),e=>e.m)/60,s:sum(a.filter(e=>e.cat=='Upstream'),e=>e.m)/sum(a,e=>e.m)})).sort((p,q)=>q.s-p.s)[0];o.push([`${x.k} loses ${x.h.toFixed(0)} h (${pc(x.s,0)} of its unplanned downtime) waiting on the centrifuge or bright tanks, not on its own equipment.`,'Action: align the brewhouse/centrifuge schedule to packaging and fix a BBT release time per order.'])}
 return o}''')
DF='''if(st.p=='df'){h+=`<div class="c w"><h3>Data dictionary & calculations (computed in SQL views, re-aggregated here)</h3><table class="tl"><tr><th>Term</th><th class="tl">Meaning</th><th class="tl">Exact calculation</th></tr>${[
['Run','One 8-hour shift slot on one packaging line producing one order','1 row in production_runs; scheduled_min = 480'],
['Planned production time (PPT)','Minutes available to produce','480 − planned events (Scheduled CIP, Planned PM)'],
['Unplanned downtime','Changeovers, breakdowns, upstream waits, material waits, minor stops','Σ downtime_events.duration_min where category ≠ Planned'],
['Run time','Minutes actually filling','PPT − unplanned downtime'],
['Standard rate','Best rate for a SKU on a line (cans/min or kegs/min); converted to hL/min','sku_line_rates.std_rate × pack volume (355 mL=0.00355 hL, 473 mL=0.00473, 30 L keg=0.3, 50 L keg=0.5)'],
['Availability','Share of planned time spent running','Run time ÷ PPT'],
['Performance','Speed vs standard while running (capped 100%): slow filling, foaming, running below rate','Total hL ÷ (run time × standard hL/min)'],
['Quality','First-pass yield','Good hL ÷ total hL; good = total − rejects − rework'],
['OEE','Overall equipment effectiveness','Availability × Performance × Quality on summed minutes and hL (not averaged percentages)'],
['Planned hL','Production plan for a run','480 × standard rate × 78% planning OEE × pack volume'],
['Production attainment','Output vs plan','Σ total hL ÷ Σ planned hL'],
['Scrap rate','Defective share of output (underfill, seam defect, high TPO/oxygen, label, keg leak)','Rejected hL ÷ total hL; rework is tracked separately'],
['Upstream wait','Packaging line stopped by the process before it: centrifuge throughput, bright tank not ready / QA hold, CO2','category = Upstream'],
['Changeover','Product flush/CIP between SKUs, plus extra time for a can or keg size change','Product changeover 30–50 min (+45 min for hard seltzer); Format changeover +60–90 min'],
['MTBF / MTTR','Reliability of equipment (breakdowns only, incl. Centrifuge fault)','Run hours ÷ breakdowns / breakdown minutes ÷ breakdowns'],
['Order status','On time: ≥90% of planned qty and ended ≤2 h after planned end · Late: ≥90% but >2 h late · Short: closed under 90% · Overdue: still open with <70% produced','Computed in vw_order_performance'],
['Schedule attainment','On-time-in-full orders ÷ orders due in the window','Count(On time) ÷ count(orders whose last run falls in the window)'],
['Prior period','Comparison window','Same-length window immediately before the selected one (n/a for 90 days)']].map(r=>`<tr><td>${r[0]}</td><td class="tl">${r[1]}</td><td class="tl">${r[2]}</td></tr>`).join('')}</table></div><div class="c"><h3>Process flow & simulated story</h3><p class="n" style="font-size:13px">Fermenters → <b>Centrifuge CF-1</b> → Bright Beer Tanks (BBT 1–6) → <b>Can Line 1</b> (360 cans/min, 12 oz) · <b>Can Line 2</b> (220 cans/min, 12 &amp; 16 oz) · <b>Keg Line</b> (0.9 kegs/min, 30 &amp; 50 L).<br>Planted patterns the SQL has to discover: Can Line 2 seamer jams (worst on Night), Night-shift rejects, hazy IPA foaming slows Can Line 2, hard seltzer needs a long flush changeover, and Can Line 1 is starved by the centrifuge on Day shift. Full SQL, schema and CSVs are in the project folder.</p></div>`}
 '''
s,n=re.subn(r"if\(st\.p=='df'\)\{.*?\n \$\('app'\)",lambda m:DF+"$('app')",s,flags=re.S);assert n==1
s=s.replace('__DATA__',json.dumps(D,separators=(',',':')))
open(R+'/dashboard/index.html','w').write(s);print('dashboard built',len(s)//1024,'KB')
