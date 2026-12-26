"""ATLAS 3.0: paper-only quantitative research engine (stdlib)."""
import math, statistics, time, json
from dataclasses import dataclass

FEE=.0005         # taker fee of Kraken perpetual futures, smallest accounts (checked 25/12/2026)
SLIP=.0005        # assumption per side
START=1000.     # fictional starting capital
CURRENCY="USD"
MAX_POS=6
MAX_EXPOSURE=.60  # share of the portfolio invested at the same time
POS_CAP=MAX_EXPOSURE/MAX_POS  # leaves room for all six positions
MIN_TRADE=5.0
# The only traded strategy: long trends on 4 h candles. On real history the 1 h
# signals earned about 0 % before costs and each round trip costs about 0.85 %,
# so shorter intervals are observed, never traded. See LISEZ-MOI.md.
TREND="Suivi de tendance"
TREND_FRAME=240
TREND_MARKETS=60     # most traded markets only
# Rules chosen on daily prices of about 90 coins, 2014-2026 (see LISEZ-MOI.md): 20-day
# breakouts paid in every period, 3-day ones never did, and a capped gain lost money.
CHANNEL=120          # 4 h candles (20 days): the level to break
EXIT=90              # 15 days: the trailing stop is the middle of this channel (better than 20 on both test periods)
CHANNEL_SHORT=60     # 10 days for bets on a fall
HIGH=360             # 60 days: a new high over this span is a good sign
TREND_STOP=3.0       # first stop, in ATR; then the middle of the channel
TREND_TRAIL=12.0     # emergency trail only
TREND_MIN_ATR=.006   # a calmer market cannot pay the fees
# Short side (simulated margin, no leverage). On long history it lost about 0.7 % per
# trade: rebounds are violent, hence a tighter stop, and half size.
SHORT="Pari à la baisse"
SHORT_STOP=4.0
SHORT_TRAIL=12.0
SHORT_RISK=.5        # bets on a fall lost in every test: half the risk
RISK_USD=5.0         # lost at the first stop, all fees included
GAIN_USD=None        # a fixed target (None: let the winners run)
TREND_CAP=.20        # largest stake, as a share of the portfolio
SHOCK=3.0            # a closed 4 h candle this many ATR against us ends the trade
# Orders. On history, waiting at the broken level beat buying at once (see LISEZ-MOI.md).
NEAR=.5             # ATR from the level: close enough for a market order
LIMIT_BARS=12        # a limit order waits 48 h
STOP_BUFFER=.05      # ATR beyond the level for stop orders
STOP_ROOM=.25        # ATR allowed between trigger and execution for stop-limit orders
WILD=.02             # from this ATR/price, a stop order becomes a stop-limit order
MAX_ORDERS=8
FEE_SHARE=.28        # above this share of the risk, fees eat the market: no trade
BORROW=.00005        # funding of the perpetual contract, always charged against us: at opening, then every 4 h
MARGIN_CALL=.20      # forced exit when a position is worth less than this share of its stake
LEVERAGES=(1,2,3,5,10,20)
AUTO=(1,1,1,2)      # multiplier Atlas picks with 0, 1, 2 or 3 good signs
LEV_ROOM=.60         # the stop may cost at most this share of the stake, else the multiplier is lowered
MAX_DELAY=4*3600     # seconds after the candle closed: a signal lives until the next one; MAX_DRIFT guards the price
MAX_DRIFT=.5         # ATR above the signal price
COOLDOWN=5*24*3600   # no new entry on a market after a loss
MAX_SAME_SIDE=4
MAX_WARN=3           # points of caution allowed in a file
STOP_WARN=1          # the same, for an order placed before the level breaks
# "agressif" looks for as many trades as possible: twice the markets and positions.
# "expert" keeps its twelve positions but only the 20 most traded markets.
MODES={"expert":dict(MAX_POS=12,MAX_EXPOSURE=.95,MAX_ORDERS=20,MAX_SAME_SIDE=10,TREND_MARKETS=20,COOLDOWN=24*3600,MAX_WARN=5,STOP_WARN=4),
    "prudent":dict(MAX_POS=6,MAX_EXPOSURE=.60,MAX_ORDERS=8,MAX_SAME_SIDE=4,TREND_MARKETS=60,COOLDOWN=2*24*3600,MAX_WARN=3,STOP_WARN=1),
    "agressif":dict(MAX_POS=12,MAX_EXPOSURE=.95,MAX_ORDERS=20,MAX_SAME_SIDE=10,TREND_MARKETS=120,COOLDOWN=24*3600,MAX_WARN=5,STOP_WARN=4)}
def set_mode(name): globals().update(MODES[name])
FRAMES={5:("Court terme",6),15:("Intraday",8),60:("Swing court",12),240:("Tendance longue",42)}
KINDS=("Tendance","Cassure","Retour à la moyenne")
def mean(v): return statistics.fmean(v)
def clamp(v,a,b): return min(b,max(a,v))
def sigmoid(x): return 1/(1+math.exp(-clamp(x,-30,30)))
def fee_price(px,side): return px*(1+SLIP if side=="buy" else 1-SLIP)

def ema(values,n):
    a=2/(n+1);v=values[0]
    out=[]
    for x in values:v+=a*(x-v);out.append(v)
    return out

def features(b,i):
    if i<49: return None
    w=b[i-49:i+1]; c=[r[4] for r in w]; p=c[-1]
    fast=mean(c[-10:]); slow=mean(c[-30:])
    gains=[c[j]-c[j-1] for j in range(len(c)-14,len(c))]
    g=sum(max(0,x) for x in gains); d=sum(max(0,-x) for x in gains)
    rsi=100*g/(g+d) if g+d else 50
    atr=mean([max(w[j][2]-w[j][3],abs(w[j][2]-w[j-1][4]),abs(w[j][3]-w[j-1][4])) for j in range(len(w)-14,len(w))])
    atr=max(atr,p*.0001)
    prev=w[-21:-1]; support=min(z[3] for z in prev); resistance=max(z[2] for z in prev)
    volume=mean([z[5] for z in prev]); vr=w[-1][5]/volume if volume else 0
    slope=(p-c[-6])/atr; trend=(fast-slow)/atr
    band=statistics.pstdev(c[-20:]); z=(p-mean(c[-20:]))/band if band else 0
    breaks=(p-resistance)/atr
    macds=[a-b for a,b in zip(ema(c,12),ema(c,26))]
    macd=macds[-1];macd_signal=ema(macds,9)[-1]
    prior,last=w[-2],w[-1]
    candle=("Englobante haussière" if prior[4]<prior[1] and last[4]>last[1] and last[1]<=prior[4] and last[4]>=prior[1] else
            "Englobante baissière" if prior[4]>prior[1] and last[4]<last[1] and last[1]>=prior[4] and last[4]<=prior[1] else "Aucune")
    # Linear regression trend line over the last 20 closes, as of decision time.
    tail=c[-20:];avg=mean(tail);slope20=sum((j-9.5)*(v-avg) for j,v in enumerate(tail))/sum((j-9.5)**2 for j in range(20))
    fvg="Haussier" if w[-1][3]>w[-3][2] else "Baissier" if w[-1][2]<w[-3][3] else "Absent"
    pattern="Cassure haussière" if p>resistance else "Cassure baissière" if p<support else "Zone de consolidation"
    return dict(x=[clamp(trend,-5,5)/5,clamp(slope,-6,6)/6,(rsi-50)/50,clamp(vr-1,-1,3)/3,clamp(breaks,-5,5)/5,clamp(z,-3,3)/3,clamp(atr/p*100,0,5)/5,clamp((macd-macd_signal)/atr,-3,3)/3,1 if candle=="Englobante haussière" else -1 if candle=="Englobante baissière" else 0],
                price=p,sma10=fast,sma30=slow,rsi=rsi,atr=atr,volume_ratio=vr,support=support,resistance=resistance,
                trend=trend,slope=slope,z=z,pattern=pattern,fvg=fvg,candle=candle,macd=macd,macd_signal=macd_signal,band_upper=avg+2*band,band_lower=avg-2*band,trendline=[w[-20][0],avg-9.5*slope20,w[-1][0],avg+9.5*slope20],
                regime="Haussier" if trend>.35 else "Baissier" if trend<-.35 else "Latéral")
def signal(kind,f):
    if kind=="Tendance": return f["trend"]>.35 and f["slope"]>0 and 45<=f["rsi"]<=76
    if kind=="Cassure": return f["price"]>f["resistance"] and f["volume_ratio"]>=1.15
    return f["regime"]!="Baissier" and f["rsi"]<42 and f["z"]<-0.6
def score(w,x): return sigmoid(w[0]+sum(a*b for a,b in zip(w[1:],x)))

def learn(b,frame):
    """Fit one logistic model per strategy on chronological forward labels.
    Validation uses a later, never-trained segment and non-overlapping entries.
    Forward holding evaluation is a proxy, not a trailing-stop backtest."""
    horizon=FRAMES[frame][1]; n=len(b); split=int(n*.7); result=[]
    if n<220: return []
    fs=[features(b,i) for i in range(n)]
    cost=2*(FEE+SLIP)+.002  # conservative assumed spread for historical proxy
    for kind in KINDS:
        train=[]; test=[]
        for i in range(49,n-horizon):
            f=fs[i]
            if not signal(kind,f): continue
            entry=b[i+1][1]; ret=b[i+horizon][4]/entry-1-cost
            # Exclude labels spanning the chronological split.
            if i+horizon<split: train.append((i,f["x"],ret))
            elif i>=split: test.append((i,f["x"],ret))
        if len(train)<35 or len(test)<12: 
            result.append(dict(kind=kind,train=len(train),test=len(test),valid=0,eligible=False,reason="Échantillon insuffisant",prob=None,net=None,win=None)); continue
        w=[0.0]*(len(train[0][1])+1)
        for epoch in range(65):
            grad=[0.0]*len(w)
            for _,x,r in train:
                err=score(w,x)-(r>0)
                grad[0]+=err
                for j,v in enumerate(x,1): grad[j]+=err*v
            for j in range(len(w)): w[j]-=.8*(grad[j]/len(train)+(.015*w[j] if j else 0))
        selected=[]; last=-horizon
        for i,x,r in test:
            if i-last>=horizon and score(w,x)>=.54: selected.append(r); last=i
        net=mean(selected) if selected else None; win=mean([float(v>0) for v in selected]) if selected else None
        eligible=len(selected)>=8 and net is not None and net>.0005 and win>=.5
        f=fs[-1]; prob=score(w,f["x"])
        result.append(dict(kind=kind,train=len(train),test=len(test),valid=len(selected),eligible=eligible,prob=prob,net=net,win=win,weights=w,
          reason="Validation positive (proxy hors échantillon)" if eligible else "Validation insuffisante ou non rentable"))
    return result

def channel_mid(b,i,short=False):
    """Middle of the channel over the last closed candles: the trailing stop."""
    w=b[max(0,i+1-(CHANNEL_SHORT if short else EXIT)):i+1];return (max(r[2] for r in w)+min(r[3] for r in w))/2
def trail(p,b):
    """Raise (or lower, for a bet on a fall) the stop after each closed candle."""
    mid=channel_mid(b,len(b)-1,is_short(p));p["stop"]=min(p["stop"],mid) if is_short(p) else max(p["stop"],mid)
def trend_features(b,i):
    """features() with the levels that matter for the 4 h rules."""
    f=features(b,i)
    if f is None: return None
    down=i>=199 and f["price"]<mean([r[4] for r in b[i-199:i+1]]);w=b[max(0,i-(CHANNEL_SHORT if down else CHANNEL)):i]
    f["resistance"]=max(r[2] for r in w);f["support"]=min(r[3] for r in w);f["high60"]=f["price"]>=max(r[4] for r in b[max(0,i+1-HIGH):i+1])
    return f
def trend_missing(b,i,f):
    """What is missing for a trend entry at candle i; an empty list means a signal."""
    if i<199: return ["il faut au moins 200 bougies d'historique"]
    out=[]
    if f["price"]<=mean([r[4] for r in b[i-199:i+1]]): out.append("la tendance de fond n'est pas haussière")
    if f["price"]<=f["resistance"]: out.append("le prix n'a pas dépassé son plus haut de 20 jours")
    if f["atr"]/f["price"]<TREND_MIN_ATR: out.append("le marché bouge trop peu pour payer les frais")
    return out
def regime(days):
    """Bitcoin daily closes -> {day start: was it above its 100-day average the day before}."""
    out={}
    for i in range(99,len(days)): out[int(days[i][0])+86400]=days[i][4]>mean([r[4] for r in days[i-99:i+1]])
    return out
def short_missing(b,i,f):
    """Mirror of trend_missing for a bet on a falling price."""
    if i<199: return ["il faut au moins 200 bougies d'historique"]
    out=[]
    if f["price"]>=mean([r[4] for r in b[i-199:i+1]]): out.append("la tendance de fond n'est pas baissière")
    if f["price"]>=f["support"]: out.append("le prix n'a pas cassé son plus bas de 10 jours")
    if f["atr"]/f["price"]<TREND_MIN_ATR: out.append("le marché bouge trop peu pour payer les frais")
    return out
def leverage(want,distance):
    """Multiplier really used: the stop must come well before the forced exit."""
    return max(1.0,min(float(want),LEV_ROOM/distance))
def choose_leverage(s,a,short):
    """Atlas picks its own multiplier for one trade: (multiplier, reasons).
    One point per sign that went with better trades on past prices (see LISEZ-MOI.md)."""
    f=a["features"];atr=f["atr"]/f["price"];good=[];bad=[]
    def mark(ok,yes,no): (good if ok else bad).append(yes if ok else no)
    mark(a.get("market_up") is not None and a["market_up"]!=short,"Bitcoin dans le même sens","Bitcoin à contre-sens")
    if short: return 1,"pari à la baisse, jamais multiplié"
    mark(bool(f.get("high60")),"plus haut de 60 jours","pas encore un plus haut de 60 jours")
    mark(atr<=.03,"marché pas trop agité","marché très agité")
    lev=AUTO[len(good)];worth=equity(s)/max(s.get("peak",START),1)
    if a.get("penalty"): lev=max(1,lev//2);bad.append("avis réservé de l'IA")
    if worth<.85: lev=max(1,lev//2);bad.append("portefeuille en recul de plus de 15 %")
    return lev,", ".join((good if lev>1 else bad) or bad)
def limits(lev):
    """Loss limits (one day, total): they widen with the multiplier, or one trade would hit them."""
    if lev=="auto": return .10,.50  # many trades live together: a tighter limit would cut good days short
    return round(min(.30,.03*lev),4),round(min(.50,.10*lev),4)
def unit_loss(px,stop,short,lev=1.0):
    """Loss per unit at the stop, all fees included (one day of borrowing for a short)."""
    out=fee_price(stop,"buy" if short else "sell")
    return out*(1+FEE)-px*(1-FEE)+7*px*BORROW if short else px*(1+FEE)-out*(1-FEE)+7*px*BORROW
def target(px,stop,short,lev=1.0):
    """Optional target: the net gain is GAIN_USD when the net loss at the stop is RISK_USD."""
    if not GAIN_USD: return None
    gain=unit_loss(px,stop,short,lev)*GAIN_USD/RISK_USD
    if short: return max((px*(1-FEE)-gain-7*px*BORROW)/((1+SLIP)*(1+FEE)),px*.05)
    return (px*(1+FEE)+gain+7*px*BORROW)/((1-SLIP)*(1-FEE))
def fee_share(atr,short,spread=0.0):
    """Share of the planned loss that goes to fees (atr as a share of the price)."""
    cost=2*(FEE+SLIP)+spread
    return cost/(cost+(SHORT_STOP if short else TREND_STOP)*atr)
def shock(row,atr,short):
    """Did this closed candle move violently against the position?"""
    return (row[1]-row[4] if short else row[4]-row[1])<-SHOCK*atr
def replay(b,side="long",allowed=lambda t:True):
    """Run the live rules over past candles, costs included: 50-day trend, order at the
    broken level (market when the price is already there), stop, trailing stop, target.
    A trade still open at the end is valued at the last close."""
    short=side=="short";d=-1 if short else 1;trades=[];i=299;n=len(b)
    stop_n,trail_n=(SHORT_STOP,SHORT_TRAIL) if short else (TREND_STOP,TREND_TRAIL)
    while i<n-1:
        f=trend_features(b,i);ma=mean([r[4] for r in b[i-299:i+1]])
        if (short_missing if short else trend_missing)(b,i,f) or d*(f["price"]-ma)<=0 or not allowed(b[i][0]+TREND_FRAME*60): i+=1;continue
        level=f["support"] if short else f["resistance"];atr=f["atr"];entry=None
        if d*(f["price"]-level)<=NEAR*atr: entry=fee_price(b[i+1][1],"sell" if short else "buy");k=i+1
        else:
            for k in range(i+1,min(n,i+1+LIMIT_BARS)):
                if d*(level-(b[k][2] if short else b[k][3]))>=0: entry=max(level,b[k][1]) if short else min(level,b[k][1]);break
        if entry is None: i+=1;continue
        stop=entry-d*stop_n*atr;take=target(entry,stop,short);best=entry;out=None;j=k
        while j<n:
            bad,good=(b[j][2],b[j][3]) if short else (b[j][3],b[j][2])
            if d*(bad-stop)<=0: out=stop if j==k else max(stop,b[j][1]) if short else min(stop,b[j][1]);break
            if take and d*(good-take)>=0: out=take;break
            mid=channel_mid(b,j,short);stop=min(stop,mid) if short else max(stop,mid)
            if shock(b[j],atr,short) or not allowed(b[j][0]+TREND_FRAME*60): out=b[j][4];break
            j+=1
        if out is None: j=n-1;out=b[j][4]
        out=fee_price(out,"buy" if short else "sell")
        trades.append(d*(out/entry-1)-FEE*(1+out/entry)-(BORROW*(1+j-k) if short else 0));i=max(j,i)+1
    return trades
def analyze_trend(b,f,frame,now):
    missing=trend_missing(b,len(b)-1,f);ok=not missing
    down=len(b)>=200 and f["price"]<mean([r[4] for r in b[-200:]])
    if len(b)>=300: f["sma50d"]=mean([r[4] for r in b[-300:]])
    # Everything is there except the break itself: a stop order can wait for it.
    room=(f["price"]-min(f["support"],b[-1][3])) if down else (max(f["resistance"],b[-1][2])-f["price"])
    setup=len(b)>=300 and f["atr"]/f["price"]>=TREND_MIN_ATR and 0<=room<=f["atr"] and (f["price"]>=f["support"] if down else f["price"]<=f["resistance"])
    setup=(SHORT if down else TREND) if setup else None
    level=min(f["support"],b[-1][3]) if down else max(f["resistance"],b[-1][2])
    if down:
        lack=short_missing(b,len(b)-1,f)
        return dict(frame=frame,style="Tendance baissière",setup=setup,level=level,bar=int(b[-1][0]),at=now,features=f,models=[],choice=None if lack else SHORT,prob=None,
            evidence=[] if lack else ["Prix sous sa moyenne sur 200 bougies : tendance de fond baissière.","Plus bas de 10 jours cassé."],
            cautions=["Un pari à la baisse perd vite si le prix rebondit."],
            explanation="Pas de pari à la baisse : "+", ".join(lack)+"." if lack else "Tendance de fond baissière et plus bas de 10 jours cassé.",chart=b[-120:])
    return dict(frame=frame,style=FRAMES[frame][0],setup=setup,level=level,bar=int(b[-1][0]),at=now,features=f,models=[],choice=TREND if ok else None,prob=None,
        evidence=["Prix au-dessus de sa moyenne sur 200 bougies : tendance de fond haussière.","Plus haut de 20 jours dépassé."] if ok else [],
        cautions=["Un gain passé ne garantit rien."],
        explanation="Tendance de fond haussière et plus haut de 20 jours dépassé." if ok else "Pas d'achat : "+", ".join(missing)+".",chart=b[-120:])

def analyze(b,frame,now):
    f=(trend_features if frame==TREND_FRAME else features)(b,len(b)-1)
    if f is None: return None
    if frame==TREND_FRAME: return analyze_trend(b,f,frame,now)
    models=learn(b,frame)
    candidates=[m for m in models if m["eligible"] and signal(m["kind"],f) and m["prob"]>=.54]
    candidates.sort(key=lambda m:(m["net"],m["prob"]),reverse=True)
    choice=candidates[0] if candidates else None
    evidence=[]; cautions=[]
    if choice:
        kind=choice["kind"]
        evidence=[f"Régime {f['regime']} ; SMA 10 {f['sma10']:.6g}, SMA 30 {f['sma30']:.6g}.",
                  f"RSI {f['rsi']:.1f} ; volume {f['volume_ratio']:.2f} fois la moyenne.",
                  f"Validation : {choice['valid']} opérations proxy ; rendement net moyen {choice['net']*100:.2f} % ; score {choice['prob']:.3f}.",
                  "Conditions propres à la stratégie : "+("écart des moyennes positif, mouvement récent positif, RSI dans la plage." if kind=="Tendance" else "clôture au-dessus de la résistance et volume élevé." if kind=="Cassure" else "écart sous la moyenne, RSI bas, hors régime baissier.")]
    if f["macd"]<f["macd_signal"]:cautions.append("MACD inférieur à son signal.")
    if f["rsi"]>70:cautions.append("RSI élevé.")
    if f["volume_ratio"]<1:cautions.append("Volume inférieur à la moyenne.")
    if f["regime"]=="Baissier":cautions.append("Contexte baissier.")
    cautions.append("Historique court et frais hypothétiques ; données fondamentales non disponibles.")
    return dict(frame=frame,style=FRAMES[frame][0],bar=int(b[-1][0]),at=now,features=f,models=models,
        evidence=evidence,cautions=cautions,choice=choice["kind"] if choice else None,prob=choice["prob"] if choice else None,
        explanation=("Signal "+choice["kind"]+" et validation chronologique positive (proxy après coûts).") if choice else
        "Aucune stratégie ne réunit signal, score et validation suffisante. Abstention.",
        chart=b[-120:])

def fresh():
    return dict(cash=START,fees=0.,peak=START,status="run",positions={},orders={},marks={},last_signal={},day="",day_start=START,heartbeat=0,cycle=0,last_error="",catalog=0,scanned=0,scan_at=0)

def is_short(p): return p.get("side")=="short"
def value(p,mark):
    """Worth of a position: its stake plus or minus the price move, less borrowing."""
    return stake(p)+p["qty"]*(mark-p["entry"])*(-1 if is_short(p) else 1)-p.get("owed",0)
def stake(p): return p.get("margin",p["qty"]*p["entry"])
def borrowed(p): return p["qty"]*p["entry"]  # funding is due on the whole contract
def slow(s): return {k:p for k,p in s["positions"].items() if not p.get("fast")}
def settle(p,price):
    """Close at this market price: (execution price, closing fee, cash returned)."""
    px=fee_price(price,"buy" if is_short(p) else "sell");fee=p["qty"]*px*FEE
    return px,fee,value(p,px)-fee
value_now=value  # manage() has a local of that name
def equity(s): return s["cash"]+sum(value(p,s["marks"].get(k,p["entry"])) for k,p in s["positions"].items())
def event(kind,sym,now,reason,**kw):
    return dict(type=kind,symbol=sym,time=now,reason=reason,**kw)

def manage(s,quotes,now,day,alerts=None):
    events=[]
    for k,q in quotes.items():
        p=s["positions"].get(k);short=p and is_short(p)
        if p and borrowed(p)>1e-9: p["owed"]=borrowed(p)*BORROW*(1+int((now-p["opened"])//14400))
        if q["bid"]>0: s["marks"][k]=q["ask"] if short else q["bid"]
    value=equity(s)
    if s["day"]!=day:
        s["day"]=day; s["day_start"]=value
        if s["status"]=="locked" and s.get("lock")=="jour": s["status"]="run"  # the daily limit lasts one day
    # Interruption preserves paper positions; no invented execution for missing quotes.
    all_fresh=all(k in quotes for k in s["positions"])
    if all_fresh:s["peak"]=max(s["peak"],value)
    daily,total=limits(s.get("lev",1));blocked=s["status"]=="locked" or (all_fresh and (value<=s["peak"]*(1-total) or value<=s["day_start"]*(1-daily)))
    if blocked:
        if s["status"]!="locked": s["lock"]="total" if value<=s["peak"]*(1-total) else "jour"
        s["status"]="locked"
    for k,p in list(s["positions"].items()):
        q=quotes.get(k)
        if not q: continue
        reason=None;short=is_short(p)
        if short:
            bid=q["ask"];p["low"]=min(p["low"],bid);p["high"]=2*p["entry"]-p["low"]  # best move, seen as a rise
            p["stop"]=min(p["stop"],p["low"]+p["trail"]) if p.get("trail") else p["stop"]
            if p["take"] and bid<=p["take"]: reason="Take profit"
            elif bid>=p["stop"]: reason="Stop suiveur" if p["stop"]<p["initial_stop"] else "Stop loss"
        else: bid=q["bid"]; p["high"]=max(p["high"],bid)
        if not short and not p.get("trail") and not p.get("fast") and p["high"]>=p["entry"]+p["risk"]:
            p["stop"]=max(p["stop"],p["high"]-p["risk"]*1.2)
        if not short and p.get("trail"): p["stop"]=max(p["stop"],p["high"]-p["trail"])
        if s["status"] in ("locked","closing"): reason="Limite globale / arrêt manuel"
        elif (short or p.get("lev",1)>1 or p.get("fast")) and value_now(p,bid)<=stake(p)*MARGIN_CALL: reason="Appel de marge"
        elif short: reason=reason or ("Durée maximale" if p["expires"] and now>=p["expires"] else None)
        elif bid<=p["stop"]: reason="Stop suiveur" if p["stop"]>p["initial_stop"] else "Stop loss"
        elif p["take"] and bid>=p["take"]: reason="Take profit"
        elif p["expires"] and now>=p["expires"]: reason="Durée maximale"
        note=None
        if not reason and (alerts or {}).get(k): reason="Sortie anticipée";note=alerts[k]
        if reason:
            px,fee,net=settle(p,bid); fee+=p.get("owed",0)
            s["cash"]+=net; s["fees"]+=fee; pnl=net-p["budget"]
            events.append(event("VENTE",k,now,reason,price=px,quantity=p["qty"],fee=fee,net=pnl,
                budget=p["budget"],entry=p["entry"],exit_stop=p["stop"],take=p["take"],trade_id=p["id"],side=p.get("side","long"),lev=p.get("lev",1),order=p.get("order"),fast=bool(p.get("fast")),note=note,high=p["high"],risk=p["risk"],
                opened=p["opened"],analysis=p["analysis"],
                review="Bilan : "+reason+". Durée "+str(round((now-p["opened"])/60))+" min ; résultat net "+f"{pnl:+.2f} $ ({pnl/p['budget']*100:+.2f} %)"+". Comparaison au risque prévu : "+f"{pnl/max(.000001,p['qty']*p['risk']):+.2f} R hors friction de référence."+ " Un résultat isolé ne valide pas la stratégie."))
            del s["positions"][k]
    if s["status"]=="closing" and not s["positions"]: s["status"]="stop"
    return events

def enter(s,sym,q,a,now,minimum=None,qty_decimals=8,costmin=0,factor=1.0):
    """factor (0..1) shrinks the size when the news is bad; it can never increase it."""
    if s["status"]!="run" or sym in s["positions"] or len(slow(s))>=MAX_POS: return None,"Portefeuille / état"
    if any(k not in s["marks"] for k in s["positions"]): return None,"Valorisation incomplète"
    if not a or not a["choice"]: return None,"Pas de signal validé"
    if now-a["bar"]>a["frame"]*60*2 or now<a["bar"]+a["frame"]*60: return None,"Signal périmé ou non clos"
    key=sym+":"+str(a["frame"])
    if s["last_signal"].get(key,0)>=a["bar"]: return None,"Bougie déjà traitée"
    bid,ask=q["bid"],q["ask"]
    if not 0<bid<=ask or (ask-bid)/bid>.005: return None,"Spread trop large"
    short=a["choice"]==SHORT;px=fee_price(bid,"sell") if short else fee_price(ask,"buy"); f=a["features"]
    trend=short or a["choice"]==TREND
    if trend and now-a["bar"]-a["frame"]*60>MAX_DELAY: return None,"Trop tard : une nouvelle bougie est close"
    if short and bid<f["price"]-MAX_DRIFT*f["atr"]: return None,"Trop tard : le prix a déjà trop baissé depuis le signal"
    if short and ask>=f["support"]: return None,"Trop tôt : le prix est repassé au-dessus de son plancher"
    if trend and not short and ask>f["price"]+MAX_DRIFT*f["atr"]: return None,"Trop tard : le prix a déjà trop monté depuis le signal"
    if trend and not short and bid<=f["resistance"]: return None,"Trop tôt : le prix est repassé sous son plafond"
    if abs(px-f["price"])/f["price"]>.025: return None,"Cours trop éloigné du signal"
    return open_position(s,sym,q,a,now,px,short,trend,minimum,qty_decimals,costmin,factor)

def open_position(s,sym,q,a,now,px,short,trend,minimum,qty_decimals,costmin,factor,order="market"):
    bid,ask=q["bid"],q["ask"];f=a["features"];key=sym+":"+str(a["frame"])
    risk=(SHORT_STOP if short else TREND_STOP)*f["atr"] if trend else max(1.6*f["atr"],px*.008)
    if risk>=px*(.25 if trend else .09): return None,"Volatilité excessive"
    val=equity(s); exposure=sum(stake(p) for p in s["positions"].values())
    # Risk includes friction; POS_CAP per position, MAX_EXPOSURE aggregate.
    stop=px+risk if short else px-risk
    want_lev,lev_why=s.get("lev",1),""
    if want_lev=="auto" and trend: want_lev,lev_why=choose_leverage(s,a,short)
    lev=leverage(want_lev,risk/px) if trend else 1.0
    if trend:  # the stake follows from the money at risk; the multiplier then scales gain and loss
        want=RISK_USD*(SHORT_RISK if short else 1)/unit_loss(px,stop,short,lev)*px*(1+FEE*lev);budget=min(want,s["cash"],val*TREND_CAP,max(0,val*MAX_EXPOSURE-exposure))
        if budget<want*.5 and budget<val*TREND_CAP*.99: return None,"Plus assez de place dans le portefeuille"
    else: budget=min(s["cash"],val*POS_CAP,max(0,val*MAX_EXPOSURE-exposure),val*.005/(risk/px+2*(FEE+SLIP)))*clamp(factor,0,1)
    qty=math.floor(budget*lev/(px*(1+FEE*lev))*10**qty_decimals)/10**qty_decimals
    gross=qty*px; fee=gross*FEE; margin=gross/lev; budget=margin+fee
    if budget<MIN_TRADE or qty< (minimum or 0) or qty<=0 or gross<costmin: return None,"Taille / minimum incompatible avec le portefeuille"
    a["plan"]={"spread":(ask-bid)/bid,"budget":budget,"risk_target":RISK_USD*lev*(SHORT_RISK if short else 1) if trend else val*.005,"leverage":lev,"estimated_risk":qty*risk+gross*2*(FEE+SLIP),"stop_distance":risk,"take_distance":None if trend and not GAIN_USD else abs(target(px,stop,short,lev)-px) if trend else 2.3*risk,"reason":"Budget limité par trésorerie, exposition, immobilisation maximale et risque cible."}
    s["cash"]-=budget; s["fees"]+=fee; s["last_signal"][key]=a["bar"]
    take=target(px,stop,short,lev) if trend else px+2.3*risk; trade_id=sym+"-"+str(int(now*1000))
    p=dict(id=trade_id,qty=qty,entry=px,budget=budget,stop=stop,initial_stop=stop,take=take,risk=risk,high=bid,
           opened=now,expires=None if trend else now+FRAMES[a["frame"]][1]*a["frame"]*60,trail=(SHORT_TRAIL if short else TREND_TRAIL)*f["atr"] if trend else None,side="short" if short else "long",low=ask,owed=gross*BORROW,margin=margin,lev=lev,order=order_name(order,short),analysis=a)
    s["positions"][sym]=p; s["marks"][sym]=ask if short else bid
    return event("ACHAT",sym,now,a["explanation"],price=px,quantity=qty,fee=fee,budget=budget,
        stop=stop,take=take,trade_id=trade_id,side=p["side"],order=p["order"],lev=lev,lev_why=lev_why,analysis=a),None

def order_name(kind,short): return ("Sell" if short else "Buy")+{"market":" by Market","limit":" Limit","stop":" Stop","stoplimit":" Stop Limit"}[kind]
def choose_order(a,q):
    """Pick one of the order types from what the chart shows."""
    f=a["features"];atr=f["atr"];side=a["choice"] or a.get("setup");short=side==SHORT;d=-1 if short else 1
    if a["choice"]:
        level=f["support"] if short else f["resistance"];now_px=q["bid"] if short else q["ask"]
        if abs(now_px-level)<=NEAR*atr and d*(now_px-level)>0: return dict(kind="market",short=short,level=now_px,why="le prix est déjà au bon endroit")
        return dict(kind="limit",short=short,level=level,until=a["bar"]+(1+LIMIT_BARS)*TREND_FRAME*60,why="le prix a déjà bougé, j'attends qu'il revienne au niveau cassé")
    level=a["level"]+d*STOP_BUFFER*atr;wild=atr/f["price"]>=WILD
    return dict(kind="stoplimit" if wild else "stop",short=short,level=level,limit=level+d*STOP_ROOM*atr if wild else None,until=a["bar"]+2*TREND_FRAME*60+600,
        why="j'attends que le niveau casse"+(", sans accepter un prix trop éloigné car ce marché bouge beaucoup" if wild else ""))
def place(s,sym,a,plan,factor,now):
    orders=s.setdefault("orders",{});old=orders.get(sym)
    if s["status"]!="run" or sym in s["positions"]: return None,"Portefeuille / état"
    if old and (old["kind"]=="limit" or old["analysis"]["bar"]==a["bar"]): return None,"Ordre déjà en attente"
    if not old and len(orders)>=MAX_ORDERS: return None,"Trop d'ordres en attente"
    f=a["features"];d=-1 if plan["short"] else 1;e=plan.get("limit") or plan["level"];stop=e-d*(SHORT_STOP if plan["short"] else TREND_STOP)*f["atr"]
    o=dict(plan,name=order_name(plan["kind"],plan["short"]),created=now,factor=factor,triggered=False,stop=stop,take=target(e,stop,plan["short"]),analysis=a)
    orders[sym]=o
    return event("ORDRE",sym,now,o["why"],order=o["name"],level=o["level"],limit=o.get("limit"),stop=o["stop"],take=o["take"],until=o["until"],side="short" if o["short"] else "long",replaced=bool(old),analysis=a),None
def drop(s,sym,why,now):
    o=s.get("orders",{}).pop(sym,None)
    return event("ANNULÉ",sym,now,why,order=o["name"],level=o["level"],side="short" if o["short"] else "long") if o else None
def work_orders(s,quotes,now,spec,check):
    """Execute, keep or cancel waiting orders. check(sym, order) returns a reason to cancel."""
    events=[]
    for sym,o in list(s.setdefault("orders",{}).items()):
        why="l'arrêt a été demandé ou une limite de perte est atteinte" if s["status"] in ("locked","closing","stop") else "le délai est passé" if now>=o["until"] else None
        if why: events.append(drop(s,sym,why,now));continue
        q=quotes.get(sym)
        if not q or s["status"]!="run": continue
        short=o["short"];d=-1 if short else 1;px=q["bid"] if short else q["ask"];go=False
        if o["kind"]=="limit": go=d*(o["level"]-px)>=0
        else:
            if d*(px-o["level"])>=0: o["triggered"]=True
            go=o["triggered"] and (o["kind"]=="stop" or d*(o["limit"]-px)>=0)
        if not go: continue
        if (q["ask"]-q["bid"])/q["bid"]>.005: continue  # wait for a normal spread
        why=check(sym,o)
        if why: events.append(drop(s,sym,why,now));continue
        if len(slow(s))>=MAX_POS or sym in s["positions"]: continue
        price=fee_price(px,"sell" if short else "buy") if o["kind"]=="stop" else px
        a=o["analysis"];a["choice"]=a["choice"] or a["setup"]
        e,why=open_position(s,sym,q,a,now,price,short,True,*spec(sym),o["factor"],o["kind"])
        if e: del s["orders"][sym];events.append(e)
        else: events.append(drop(s,sym,why,now))
    return events
