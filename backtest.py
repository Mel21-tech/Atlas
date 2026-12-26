"""Real test on past prices: the live engine, order by order, on one shared portfolio.

Runs in its own process (python backtest.py job.json out.json) so the live engine never
waits. Prices: hourly candles from Coinbase's public API, grouped by 4 h, cached on disk.
What the past cannot give is left out: headlines, project sheets, order books.
"""
import json, math, os, sqlite3, sys, time, urllib.error, urllib.request
import engine as E, fast as Q

STEP=E.TREND_FRAME*60
MINUTE=60
URL="https://api.exchange.coinbase.com/products/{}-USD/candles?granularity=3600&start={}&end={}"

# --- prices ------------------------------------------------------------
class Prices:
    def __init__(self,path):
        self.db=sqlite3.connect(path);self.db.execute("CREATE TABLE IF NOT EXISTS hours (base TEXT,t INTEGER,o REAL,h REAL,l REAL,c REAL,v REAL,PRIMARY KEY(base,t)) WITHOUT ROWID")
        self.db.execute("CREATE TABLE IF NOT EXISTS done (base TEXT,t INTEGER,PRIMARY KEY(base,t)) WITHOUT ROWID");self.last=0.0
    def get(self,url):
        for turn in range(4):
            time.sleep(max(0,.35-(time.monotonic()-self.last)));self.last=time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"ATLAS-paper/5.2","Accept":"application/json"}),timeout=20) as r: return json.loads(r.read(2_000_000))
            except urllib.error.HTTPError as e:
                if e.code in (400,404): return None
                if turn==3: raise
            except (urllib.error.URLError,TimeoutError):
                if turn==3: raise
            time.sleep(2**turn)
    def fill(self,base,start,end):
        """Download the missing blocks of 300 hours. False when Coinbase does not list it."""
        size=300*3600;known={r[0] for r in self.db.execute("SELECT t FROM done WHERE base=?",(base,))}
        iso=lambda t:time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(t));empty=0
        for t in range(end//size*size,start-1,-size):  # newest first: stop once the coin did not exist yet
            if t in known: continue
            rows=self.get(URL.format(base,iso(t),iso(t+size-3600)))
            if rows is None: return False
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO hours VALUES(?,?,?,?,?,?,?)",[(base,int(x[0]),x[3],x[2],x[1],x[4],x[5]) for x in rows])
                if t+size<end: self.db.execute("INSERT OR REPLACE INTO done VALUES(?,?)",(base,t))
            empty=0 if rows else empty+1
            if empty>=2: break
        return True
    def bars(self,base,start,end):
        return group(self.db.execute("SELECT t,o,h,l,c,v FROM hours WHERE base=? AND t>=? AND t<? ORDER BY t",(base,start,end)).fetchall(),end)
def group(rows,end):
    """Hourly rows -> continuous, closed 4 h candles. An hour without a trade keeps the last price."""
    out=[]
    for t,o,h,l,c,v in rows:
        if not 0<l<=min(o,c)<=max(o,c)<=h: continue
        k=int(t)//STEP*STEP
        if out and out[-1][0]==k: b=out[-1];b[2]=max(b[2],h);b[3]=min(b[3],l);b[4]=c;b[5]+=v
        else:
            while out and k-out[-1][0]>STEP: p=out[-1][4];out.append([out[-1][0]+STEP,p,p,p,p,0.0])
            out.append([k,o,h,l,c,v])
    while out and out[-1][0]+STEP>end: out.pop()
    return out
def daily(b):
    out=[]
    for r in b:
        k=r[0]//86400*86400
        if out and out[-1][0]==k: d=out[-1];d[2]=max(d[2],r[2]);d[3]=min(d[3],r[3]);d[4]=r[4]
        else: out.append([k,*r[1:]])
    return out

# --- signals (the same for every variant) ------------------------------
def signals(b):
    """{candle index: analysis} wherever the live engine would open a file."""
    out={}
    for i in range(299,len(b)):
        w=b[i-299:i+1];f=E.trend_features(w,299);f["high60"]=f["price"]>=max(r[4] for r in b[max(0,i+1-E.HIGH):i+1]);a=E.analyze_trend(w,f,E.TREND_FRAME,b[i][0]+STEP)
        side=a["choice"] or a["setup"]
        if side and (f["price"]-f["sma50d"])*(-1 if side==E.SHORT else 1)>0: a.pop("chart");a["features"]={k:f[k] for k in ("price","atr","support","resistance","sma50d","high60")};out[i]={k:a[k] for k in ("frame","bar","choice","setup","level","features","explanation")}
    return out

# --- portfolio ----------------------------------------------------------
def quote(p,spread): return dict(bid=p*(1-spread/2),ask=p*(1+spread/2))
def walk(row,p,o):
    """Order in which the prices of a candle are visited: always the harsher one."""
    _,op,hi,lo,cl,_=row
    if p: down=not E.is_short(p)
    else: down=o["short"]==(o["kind"]!="limit")
    return [op,lo,hi,cl] if down else [op,hi,lo,cl]
def run(markets,up,start,fee_share=None,sides=("long","short"),kinds=None,daily_reset=True,full=True,top=None,guard=True,lev=1,rank=6,**const):
    """markets: {symbol: dict(bars, signals, spread, shortable, volume)}. up(t): Bitcoin above its 100-day mean?"""
    # top: only the most traded markets of the last `rank` candles, as known at that moment.
    old={k:getattr(E,k) for k in const}
    for k,v in const.items(): setattr(E,k,v)
    try: return _run(markets,up,start,fee_share,sides,kinds,daily_reset,full,guard,lev,top,rank)
    finally:
        for k,v in old.items(): setattr(E,k,v)
def traded(b,n):
    """Dollars traded over the last n candles, at each candle."""
    out=[];s=0.0
    for i,r in enumerate(b):
        s+=r[4]*r[5]-(b[i-n][4]*b[i-n][5] if i>=n else 0);out.append(s)
    return out
def _run(markets,up,start,fee_share,sides,kinds,daily_reset,full,guard,lev,most=None,rank=6):
    flow={k:traded(m["bars"],rank) for k,m in markets.items()}
    total=E.limits(lev)[1];s=E.fresh();s["lev"]=lev;s["orders"]={};index={k:{int(r[0]):i for i,r in enumerate(m["bars"])} for k,m in markets.items()}
    times=sorted({t for k in index for t in index[k] if t>=start});sold=[];lost={};shock=set();curve=[];locks=0;top=E.START;lock_at=None
    spec=lambda k:(0,8,0)
    def side_count(short): return sum(E.is_short(p)==short for p in s["positions"].values())
    def check(sym,o):
        u=up(s["heartbeat"])
        if u is None or (u if o["short"] else guard and not u): return "marché global"
        if side_count(o["short"])>=E.MAX_SAME_SIDE: return "trop de positions"
    def note(es):
        for e in es:
            if e["type"]=="VENTE":
                sold.append(e)
                if e["net"]<0: lost[e["symbol"]]=e["time"]
    for t in times:
        day=time.strftime("%Y-%m-%d",time.gmtime(t));s["heartbeat"]=t;was=s["status"]
        if s["status"]=="locked" and daily_reset and day!=s["day"] and E.equity(s)>s["peak"]*(1-total): s["status"]=was="run"
        for sym in list(dict.fromkeys([*s["positions"],*s["orders"]])):
            i=index[sym].get(t)
            if i is None or sym not in s["positions"] and sym not in s["orders"]: continue  # expired meanwhile
            m=markets[sym];row=m["bars"][i];sp=m["spread"];prev=None;now=t+30
            for target in walk(row,s["positions"].get(sym),s["orders"].get(sym)):
                # Stop at every price that matters on the way, as the 30 s polling would.
                for _ in range(8):
                    p=s["positions"].get(sym);o=s["orders"].get(sym);levels=[]
                    if p: buy=E.is_short(p);levels=[(x,buy) for x in (p["stop"],p["take"]) if x]
                    elif o: levels=[(x,not o["short"]) for x in (o["level"],o.get("limit")) if x]
                    else: break
                    mids=[x/(1+sp/2) if ask else x/(1-sp/2) for x,ask in levels]
                    if prev is None: nxt=target
                    else:
                        d=1 if target>=prev else -1;mids=[x*(1+d*1e-9) for x in mids];mids=[x for x in mids if d*(x-prev)>0 and d*(target-x)>0]
                        nxt=min(mids,key=lambda x:abs(x-prev)) if mids else target
                    q={sym:quote(nxt,sp)};now+=30
                    if full: s["peak"]=0.0  # measure the whole period; the 10 % lock is only dated
                    note(E.manage(s,q,now,s["day"] or day));E.work_orders(s,q,now,spec,check);prev=nxt
                    if nxt==target: break
                prev=target
        close=t+STEP;s["heartbeat"]=close;q={};alerts={}
        for sym,p in s["positions"].items():
            i=index[sym].get(t)
            if i is None: continue
            if close>p["opened"]: E.trail(p,markets[sym]["bars"][max(0,i+1-max(E.EXIT,E.CHANNEL_SHORT)):i+1])
            row=markets[sym]["bars"][i];q[sym]=quote(row[4],markets[sym]["spread"]);u=up(close)
            if u is not None and (u if E.is_short(p) else guard and not u): alerts[sym]="marché global"
            elif t>=p["opened"]-STEP and E.shock(row,p["analysis"]["features"]["atr"],E.is_short(p)) and close>p["opened"]: alerts[sym]="grosse bougie"
        if full: s["peak"]=0.0
        note(E.manage(s,q,close,day,alerts))
        if s["status"]=="locked" and was!="locked": locks+=1
        E.work_orders(s,{},close,spec,check)
        found=[(k,index[k].get(t)) for k in markets];found=sorted(((k,i) for k,i in found if i is not None),key=lambda x:-flow[x[0]][x[1]])[:most]
        for sym,i in [x for x in found if s["status"]=="run" and x[1] in markets[x[0]]["signals"]]:
            m=markets[sym];a=dict(m["signals"][i]);side=a["choice"] or a["setup"];short=side==E.SHORT;u=up(close);f=a["features"]
            if ("short" if short else "long") not in sides or short and not m["shortable"] or u is None or (u if short else guard and not u): continue
            if side_count(short)>=E.MAX_SAME_SIDE or close-lost.get(sym,-1e12)<E.COOLDOWN or (E.SHORT_STOP if short else E.TREND_STOP)*f["atr"]/f["price"]>=.25: continue
            if fee_share is not None and E.fee_share(f["atr"]/f["price"],short,m["spread"])>fee_share: continue
            a["market_up"]=u;qt=quote(f["price"],m["spread"]);plan=E.choose_order(a,qt)
            if kinds and plan["kind"] not in kinds: continue
            if plan["kind"]=="market": 
                e,_=E.enter(s,sym,qt,a,close+MINUTE)
                if e: s["orders"].pop(sym,None)
            else: E.place(s,sym,a,plan,1.0,close+MINUTE)
        v=E.equity(s);top=max(top,v)
        if lock_at is None and v<=top*(1-total): lock_at=close
        curve.append((close,v))
    return dict(sold=sold,curve=curve,locks=locks,status=s["status"],fees=s["fees"],lock_at=lock_at,open=len(s["positions"]))
def report(r):
    n=[e["net"] for e in r["sold"]];w=[x for x in n if x>0];l=[x for x in n if x<=0];peak=E.START;draw=0.0
    for _,v in r["curve"]: peak=max(peak,v);draw=max(draw,1-v/peak)
    mid=(r["curve"][0][0]+r["curve"][-1][0])/2 if r["curve"] else 0;halves=[sum(e["net"] for e in r["sold"] if (e["time"]>=mid)==k) for k in (False,True)]
    return dict(lock_at=r["lock_at"],halves=halves,count=len(n),net=r["curve"][-1][1]-E.START if r["curve"] else 0.0,average=sum(n)/len(n) if n else None,win=len(w)/len(n) if n else None,factor=sum(w)/-sum(l) if l and sum(l)<0 else None,
        worst=min(n,default=None),drawdown=draw,fees=r["fees"],locks=r["locks"],status=r["status"],
        long=[sum(not e["side"]=="short" for e in r["sold"]),sum(e["net"] for e in r["sold"] if e["side"]!="short")],short=[sum(e["side"]=="short" for e in r["sold"]),sum(e["net"] for e in r["sold"] if e["side"]=="short")])
def split(r,key):
    out={}
    for e in r["sold"]: g=out.setdefault(key(e),[0,0.0,0.0]);g[0]+=1;g[1]+=e["net"];g[2]+=e["fee"]+e["budget"]*E.FEE
    return out
def thin(c,n=240):
    k=max(1,len(c)//n);return [[int(t),round(v,2)] for t,v in c[::k]+(c[-1:] if (len(c)-1)%k else [])]

VARIANTS=[("Réglages actuels",{}),("Achats seuls",dict(sides=("long",))),("Paris à la baisse seuls",dict(sides=("short",))),
    ("Avec les anciens frais (0,40 %)",dict(FEE=.004,BORROW=.0002)),("Avec les vrais arrêts de sécurité",dict(full=False)),("Sortie sur 20 jours, comme avant",dict(EXIT=120)),("Stop plus large",dict(TREND_STOP=4.)),("Mise plus grosse de moitié",dict(RISK_USD=7.5)),
    *[(f"{n} marchés",dict(top=n)) for n in (10,30,40,60,120)],
    ("Multiplicateur ×1",dict(lev=1)),("Multiplicateur ×2",dict(lev=2)),("Multiplicateur ×3",dict(lev=3)),
    ("Multiplicateur choisi par Atlas, jusqu'à ×3",dict(lev="auto",AUTO=(1,1,2,3))),("Multiplicateur choisi par Atlas, jusqu'à ×5",dict(lev="auto",AUTO=(1,2,3,5)))]
def quick(db,job,start,now,cfg):
    """The fast rules on the same two years, hour by hour."""
    first=start//3600-1250;mk={}
    for m in [dict(base="BTC",symbol="BTC",price=None,category="Crypto")]+[x for x in job["markets"] if x["base"]!="BTC" and x["shortable"] and x.get("category","Crypto")=="Crypto"]:
        rows=[];flow=[];total=0.0
        for t,o,h,l,c,v in db.db.execute("SELECT t,o,h,l,c,v FROM hours WHERE base=? AND t>=? AND t<? ORDER BY t",(m["base"],first*3600,now)):
            if not 0<l<=min(o,c)<=max(o,c)<=h: continue
            while rows and t-rows[-1][0]>3600: p=rows[-1][4];rows.append((rows[-1][0]+3600,p,p,p,p,0.0))
            rows.append((t,o,h,l,c,v))
        if len(rows)<1300 or m["price"] and abs(math.log(rows[-1][4]/m["price"]))>.2: continue
        for i,r in enumerate(rows): total+=r[4]*r[5]-(rows[i-24][4]*rows[i-24][5] if i>=24 else 0);flow.append(total)
        feats=Q.series(rows)
        if m["base"]=="BTC": btc={rows[0][0]//3600+i:x for i,x in enumerate(feats) if x}
        mk[m["symbol"]]=Q.pack(rows[0][0]//3600,rows,feats,flow,btc)
    every=tuple(k for k in Q.RULES if (cfg.get("spark",True) or k not in Q.SPARKS) and (cfg.get("shorts",True) or Q.RULES[k][0]>0));s0=start//3600;out=[]
    for name,kw in [("Trades rapides, réglages actuels",{}),("Sans les éclairs",dict(names=tuple(k for k in every if k not in Q.SPARKS))) if cfg.get("spark",True) else ("Avec les éclairs en plus",dict(names=tuple(k for k in Q.RULES if k in every or k in Q.SPARKS))),("Avec les vrais arrêts de sécurité",dict(limits=E.limits("auto"))),("Mise doublée",dict(lots=2.0)),("Mise divisée par deux",dict(lots=.5)),("20 marchés",dict(top=20)),("50 marchés",dict(top=50)),("Avec les anciens frais (0,40 %)",dict(cost=.009))]:
        r=Q.run(mk,s0,**dict(dict(names=every),**kw));out.append(Q.report(r,s0,name))
        if name.startswith("Trades"): full=[(int(t),v) for t,v in r["curve"]];curve=thin(r["curve"]);months=sorted([k,*v] for k,v in by_month(r["done"]).items())
    return dict(variants=out,curve=curve,full=full,months=months,markets=len(mk))
def together(slow,fast):
    """Both kinds of trades on one account of 1 000 $, day by day."""
    a={int(t)//86400:v for t,v in slow};b={int(t)//86400:v for t,v in fast};last=[E.START,E.START];curve=[]
    for d in sorted(set(a)|set(b)):
        last=[a.get(d,last[0]),b.get(d,last[1])];curve.append((d*86400,last[0]+last[1]-E.START))
    peak=E.START;draw=0.0
    for _,v in curve:peak=max(peak,v);draw=max(draw,1-v/peak)
    week=[y[1]-x[1] for x,y in zip(curve[::7],curve[7::7])];day=[y[1]-x[1] for x,y in zip(curve,curve[1:])]
    return dict(net=curve[-1][1]-E.START,drawdown=draw,curve=thin(curve),good_days=sum(x>0 for x in day)/max(1,len(day)),good_weeks=sum(x>0 for x in week)/max(1,len(week)))
def by_month(done):
    out={}
    for x in done: g=out.setdefault(time.strftime("%Y-%m",time.gmtime(x[0]*3600)),[0,0.0]);g[0]+=1;g[1]+=x[1]
    return out
def main(job,out):
    now=int(time.time())//STEP*STEP;job=json.load(open(job));days=job.get("days",730);start=now-days*86400;first=start-100*86400
    db=Prices(job["cache"]);cfg=job.get("config") or {};E.set_mode(cfg.get("mode","prudent"));markets={};skipped=[];progress=lambda x:open(out+".step","w").write(x)
    db.fill("BTC",first,now);days_btc=daily(db.bars("BTC",first,now));reg=E.regime(days_btc)
    for n,m in enumerate(job["markets"]):
        progress(f"{n+1} marchés sur {len(job['markets'])}")
        try: ok=db.fill(m["base"],start-50*86400,now)
        except Exception as e: print("Backtest",m["base"],str(e)[:80],flush=True);ok=False
        b=db.bars(m["base"],start-50*86400,now) if ok else []
        if len(b)<400 or abs(math.log(b[-1][4]/m["price"]))>.2: skipped.append(m["base"]);continue  # other coin, same ticker
        markets[m["symbol"]]=dict(bars=b,signals=signals(b),spread=max(.0002,min(.005,m["spread"])),shortable=m["shortable"],volume=m["volume"],name=m["name"])
    progress("calcul des résultats")
    if not markets: raise SystemExit("aucun marché")
    up=lambda t:reg.get(int(t//86400)*86400);base=dict(E.MODES[cfg.get("mode","prudent")],fee_share=E.FEE_SHARE,lev=cfg.get("lev",1),guard=cfg.get("guard",True),sides=("long","short") if cfg.get("shorts",True) else ("long",),top=E.TREND_MARKETS);rows=[];main_run=None
    for name,kw in VARIANTS+[("Sans protection quand le marché baisse",dict(guard=False)) if base["guard"] else ("Avec la protection quand le marché baisse",dict(guard=True))]:
        r=run(markets,up,start,**dict(base,**kw));rows.append(dict(report(r),name=name))
        if main_run is None: main_run=r
    per=sorted(([markets[k]["name"],*v] for k,v in split(main_run,lambda e:e["symbol"]).items()),key=lambda x:-x[2])
    btc=[r for r in days_btc if r[0]>=start]
    res=dict(at=time.time(),config=cfg,days=days,markets=len(markets),skipped=skipped,variants=rows,curve=thin(main_run["curve"]),bench=thin([(r[0]+86400,E.START*r[4]/btc[0][1]) for r in btc]),
        per_market=per,months=sorted([k,*v[:2]] for k,v in split(main_run,lambda e:time.strftime("%Y-%m",time.gmtime(e["time"]))).items()),reasons=sorted(([k,*v[:2]] for k,v in split(main_run,lambda e:e["reason"]).items()),key=lambda x:-x[1]),
        orders=[[k,*v[:2]] for k,v in split(main_run,lambda e:e["order"]).items()])
    if cfg.get("fast",True):
        progress("trades rapides");markets.clear()
        try: res["fast"]=quick(db,job,start,now,cfg);res["total"]=together(main_run["curve"],res["fast"].pop("full"))
        except Exception as e: print("Test des trades rapides :",repr(e)[:200],flush=True)
    with open(out+".tmp","w") as f: json.dump(res,f,ensure_ascii=False)
    os.replace(out+".tmp",out)
if __name__=="__main__": main(sys.argv[1],sys.argv[2])
