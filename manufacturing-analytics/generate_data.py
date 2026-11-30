"""Simulate 90 days of a craft-beverage plant, load SQLite, validate, run SQL, export CSVs, build dashboard."""
import sqlite3,random,csv,os,subprocess,datetime as dt
R=random.Random(7);U=R.uniform;ROOT=os.path.dirname(os.path.abspath(__file__));D0=dt.datetime(2026,8,21)
DB=ROOT+'/manufacturing.db'
if os.path.exists(DB):os.remove(DB)
db=sqlite3.connect(DB);db.executescript(open(ROOT+'/sql/schema.sql').read())
T=lambda x:x.strftime('%Y-%m-%d %H:%M:%S')
SH=[(1,'Day','06:00','14:00','M. Alvarez / Team A'),(2,'Evening','14:00','22:00','J. Okafor / Team B'),(3,'Night','22:00','06:00','R. Lindqvist / Team C')]
LN=[(1,'Can Line 1','Can filler','cans',360,8),(2,'Can Line 2','Can filler','cans',220,8),(3,'Keg Line','Keg filler','kegs',0.9,8)]
P=[('IPA-355C','Hazy IPA 12oz Can','IPA','355 mL can',.00355,.82),('IPA-473C','Hazy IPA 16oz Can','IPA','473 mL can',.00473,.82),('LGR-355C','Lager 12oz Can','Lager','355 mL can',.00355,1),('LGR-473C','Lager 16oz Can','Lager','473 mL can',.00473,1),
('PLS-355C','Pilsner 12oz Can','Lager','355 mL can',.00355,1),('STT-355C','Nitro Stout 12oz Can','Stout','355 mL can',.00355,.85),('WHT-355C','Wheat 12oz Can','Wheat','355 mL can',.00355,.95),('SOR-473C','Fruited Sour 16oz Can','Sour','473 mL can',.00473,.9),
('SLZ-355C','Hard Seltzer 12oz Can','Seltzer','355 mL can',.00355,1),('IPA-50K','Hazy IPA 50L Keg','IPA','50 L keg',.5,.9),('LGR-50K','Lager 50L Keg','Lager','50 L keg',.5,1),('PLS-30K','Pilsner 30L Keg','Lager','30 L keg',.3,1.15),
('STT-30K','Stout 30L Keg','Stout','30 L keg',.3,.95),('WHT-50K','Wheat 50L Keg','Wheat','50 L keg',.5,.95)]
FMT={p[0]:p[3] for p in P};VOL={p[0]:p[4] for p in P}
C355=[p[0] for p in P if p[3]=='355 mL can'];C473=[p[0] for p in P if p[3]=='473 mL can'];KEG=[p[0] for p in P if 'keg' in p[3]]
RT={}
for p in P:
    for lid,rated,_ in [(1,360,C355),(2,220,C355+C473),(3,.9,KEG)]:
        if p[0] in _: RT[(p[0],lid)]=rated*p[5]*(.92 if(p[0] in C473)else 1)
assets=[];AID={}
def aa(n,ar,l=None):assets.append((len(assets)+1,n,ar,l));return len(assets)
CF=aa('Centrifuge CF-1','Centrifuge');BBT=aa('Bright Beer Tanks (BBT 1-6)','Cellar');CIP=aa('CIP Skid','Utilities');CO2=aa('CO2 & Utilities','Utilities');MAT=aa('Packaging Materials','Warehouse')
for lid,n in((1,'Can Line 1'),(2,'Can Line 2')):
    for k in('Filler','Seamer','Depalletizer','Sleever','Case Packer'):AID[(lid,k)]=aa(f'{n} {k}','Packaging',lid)
for k in('Washer','Filler'):AID[(3,k)]=aa(f'Keg Line {k}','Packaging',3)
BD={1:[('Filler valve fault','Filler',35),('Seamer jam','Seamer',25),('Depalletizer fault','Depalletizer',25),('Sleever fault','Sleever',15)],
2:[('Filler valve fault','Filler',20),('Seamer jam','Seamer',50),('Depalletizer fault','Depalletizer',15),('Sleever fault','Sleever',15)],
3:[('Keg washer fault','Washer',45),('Keg filler seal fault','Filler',35),('Keg conveyor fault','Washer',20)]}
orders=[];runs=[];evs=[];quals=[];rid=eid=0
for lid,ln,_,_,rated,_ in LN:
    prev=None;cur=None;left=0
    for d in range(90):
        for s in(1,2,3):
            wk=(d+D0.weekday())%7>=5;sk=.62 if wk else .30
            if lid==3 and s==3:sk=max(sk,.8)
            if R.random()<sk:continue
            if left<=0:
                pool=C355 if lid==1 else KEG if lid==3 else (C473 if R.random()<.7 else C355)
                cur=dict(sku=R.choice(pool),line=lid,pri='High' if R.random()<.2 else 'Medium' if R.random()<.5 else 'Low',slip=0 if R.random()<.75 else U(4,30),runs=[]);orders.append(cur);left=R.choice([1,2,2,3])
            left-=1;sku=cur['sku'];rate=RT[(sku,lid)];st=D0+dt.timedelta(days=d,hours=[6,14,22][s-1]);en=st+dt.timedelta(hours=8);rid+=1
            fa=AID[(lid,'Filler')];E=[]
            def ad(reason,cat,asset,m):E.append([reason,cat,asset,max(1,round(m))])
            if prev and prev!=sku:
                ad('Product changeover','Changeover',fa,U(30,50)+(45 if sku=='SLZ-355C' else 0))
                if FMT[prev]!=FMT[sku]:ad('Format changeover','Changeover',fa,U(60,90))
            prev=sku
            if R.random()<.12:ad('Scheduled CIP','Planned',CIP,U(50,75))
            if R.random()<.06:ad('Planned PM','Planned',fa,U(60,120))
            lam=.30*(2.4 if lid==2 else .8 if lid==3 else 1)*(1.5 if lid==2 and s==3 else 1)
            for _ in range(3):
                if R.random()<lam/3:
                    b=R.choices(BD[lid],weights=[x[2] for x in BD[lid]])[0];ad(b[0],'Breakdown',AID[(lid,b[1])],U(15,60)*(1.3 if lid==2 else 1))
            if R.random()<.025:ad('Centrifuge fault','Breakdown',CF,U(30,90))
            if R.random()<(.24 if lid==1 and s==1 else .14 if lid==1 else .05):ad('Centrifuge throughput limit','Upstream',CF,U(20,50))
            if R.random()<(.12 if lid==3 else .07):ad('BBT not ready / QA hold','Upstream',BBT,U(30,90))
            if R.random()<.02:ad('CO2 shortage','Upstream',CO2,U(20,40))
            if R.random()<.06:ad('Can/lid shortage' if lid<3 else 'Keg shortage','Material',MAT,U(15,45))
            if R.random()<.6:ad('Minor stops (aggregated)','Minor stop',AID[(lid,'Case Packer' if lid<3 else 'Filler')],U(5,20))
            tot=sum(e[3] for e in E)
            if tot>420:
                for e in E:e[3]=max(1,round(e[3]*420/tot))
            tot=sum(e[3] for e in E);R.shuffle(E);gap=(480-tot)//(len(E)+1);t=R.randint(0,max(gap,0));rows=[]
            for e in E:
                eid+=1;a=st+dt.timedelta(minutes=t);rows.append((eid,rid,e[2],e[0],e[1],T(a),T(a+dt.timedelta(minutes=e[3])),e[3]));t+=e[3]+R.randint(0,max(gap,0))
            evs+=rows;pm=sum(e[3] for e in E if e[1]=='Planned');dtm=tot-pm;runm=480-pm-dtm
            perf=U(.86,.97)*(.95 if lid==2 else 1)*(.82 if lid==2 and sku.startswith('IPA') else 1)*(.9 if lid==3 and sku.startswith('STT') else 1)
            u=round(runm*rate*perf)
            rej=.012+(.014 if s==3 else 0)+(.004 if lid==2 else 0)+(.01 if lid==2 and s==3 else 0)+(U(.05,.10) if R.random()<.04 else 0)
            j=round(u*rej*U(.8,1.2));w=round(u*.01*U(.5,1.5))
            dw=[('Underfill',40),('Seam defect',30+(30 if lid==2 and s==3 else 0)),('High TPO',20),('Label',10)] if lid<3 else [('Keg leak',50),('Underfill',30),('High TPO',20)]
            defect=R.choices([x[0] for x in dw],weights=[x[1] for x in dw])[0]
            runs.append([rid,None,lid,s,T(st),T(en),480,u,cur]);quals.append((rid,u,u-j-w,j,w,defect));cur['runs'].append(runs[-1]);cur['plan']=cur.get('plan',0)+round(480*rate*.78)
orders.sort(key=lambda o:o['runs'][0][4]);O=[];B=[]
for i,o in enumerate(orders):
    oid=f'MO-{1001+i}';sl=dt.timedelta(hours=o['slip']);fs=dt.datetime.fromisoformat(o['runs'][0][4]);le=dt.datetime.fromisoformat(o['runs'][-1][5]);act=sum(r[7] for r in o['runs']);bid=f'B26-{i+1:04d}'
    for r in o['runs']:r[1]=oid
    B.append((bid,[p[2] for p in P if p[0]==o['sku']][0],f'BBT-{R.randint(1,6)}',round(o['plan']*VOL[o['sku']]*1.03,1),T(fs-dt.timedelta(days=1)),'Released'))
    O.append((oid,bid,o['sku'],o['line'],o['plan'],T(fs-sl),T(le-sl),o['pri'],'Open' if act<.7*o['plan'] else 'Closed'))
runs=[r[:8] for r in runs]
def ins(t,rows):db.executemany(f'INSERT INTO {t} VALUES({",".join("?"*len(rows[0]))})',rows)
ins('shifts',SH);ins('production_lines',LN);ins('products',[p[:5] for p in P]);ins('sku_line_rates',[(k[0],k[1],round(v,4),round(60/v,3)) for k,v in RT.items()]);ins('assets',assets);ins('batches',B);ins('production_orders',O);ins('production_runs',runs);ins('downtime_events',evs);ins('quality_records',quals);db.commit()
# ---- validation: business rules ----
q=lambda s:db.execute(s).fetchall()
assert not q("SELECT 1 FROM downtime_events d JOIN production_runs r USING(run_id) WHERE d.start_ts<r.start_ts OR d.end_ts>r.end_ts")
assert not q("SELECT 1 FROM (SELECT run_id,SUM(duration_min) m FROM downtime_events GROUP BY run_id) WHERE m>480")
assert not q("SELECT 1 FROM quality_records WHERE good_units+reject_units+rework_units<>total_units OR good_units>total_units")
assert not q("SELECT 1 FROM (SELECT end_ts, LEAD(start_ts) OVER (PARTITION BY line_id ORDER BY start_ts) n FROM production_runs) WHERE n<end_ts")
assert not q("SELECT 1 FROM production_runs r JOIN quality_records q USING(run_id) WHERE r.actual_qty_units<>q.total_units")
print('checks passed | runs',len(runs),'events',len(evs),'orders',len(O))
for t in('shifts','production_lines','products','sku_line_rates','assets','batches','production_orders','production_runs','downtime_events','quality_records'):
    cur_=db.execute(f'SELECT * FROM {t}');w=csv.writer(open(f'{ROOT}/data/{t}.csv','w',newline=''));w.writerow([c[0] for c in cur_.description]);w.writerows(cur_)
db.executescript(open(ROOT+'/sql/views.sql').read())
for blk in open(ROOT+'/sql/analysis_queries.sql').read().split(';'):
    if blk.strip():
        lab=blk.strip().splitlines()[0];print(lab)
        for row in db.execute(blk):print('  ',row)
subprocess.run(['python3',ROOT+'/dashboard/build_dashboard.py'],check=True)
