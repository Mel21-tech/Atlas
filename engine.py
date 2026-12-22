"""ATLAS 3.0: paper-only quantitative research engine (stdlib)."""
import math, statistics, time, json
from dataclasses import dataclass

FEE=.004          # scenario, not an actual fee quote
SLIP=.0005        # assumption per side
START=1000.     # fictional starting capital
CURRENCY="USD"
MAX_POS=6
MAX_EXPOSURE=.60  # share of the portfolio invested at the same time
POS_CAP=MAX_EXPOSURE/MAX_POS  # leaves room for all six positions
MIN_TRADE=5.0
# Test mode: fictional trades on a bare signal, to collect real results.
TRIAL_FRAME=60
TRIAL_FACTOR=.5
TRIAL_MARKETS=40   # most traded markets only
TRIAL_SLOTS=5      # one of the six places stays free for a validated signal
FRAMES={5:("Court terme",6),15:("Intraday",8),60:("Swing court",12)}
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

def analyze(b,frame,now):
    f=features(b,len(b)-1)
    if f is None: return None
    models=learn(b,frame)
    candidates=[m for m in models if m["eligible"] and signal(m["kind"],f) and m["prob"]>=.54]
    candidates.sort(key=lambda m:(m["net"],m["prob"]),reverse=True)
    choice=candidates[0] if candidates else None
    evidence=[]; cautions=[]
    trials=[m for m in models if signal(m["kind"],f)]
    trial=max(trials,key=lambda m:m["prob"] if m["prob"] is not None else .5)["kind"] if trials else None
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
        evidence=evidence,cautions=cautions,choice=choice["kind"] if choice else None,prob=choice["prob"] if choice else None,trial=trial,
        explanation=("Signal "+choice["kind"]+" et validation chronologique positive (proxy après coûts).") if choice else
        "Aucune stratégie ne réunit signal, score et validation suffisante. Abstention.",
        chart=b[-120:])

def fresh():
    return dict(cash=START,fees=0.,peak=START,status="run",positions={},marks={},last_signal={},day="",day_start=START,heartbeat=0,cycle=0,last_error="",catalog=0,scanned=0,scan_at=0)

def equity(s): return s["cash"]+sum(p["qty"]*s["marks"].get(k,p["entry"]) for k,p in s["positions"].items())
def event(kind,sym,now,reason,**kw):
    return dict(type=kind,symbol=sym,time=now,reason=reason,**kw)

def manage(s,quotes,now,day):
    events=[]
    for k,q in quotes.items():
        if q["bid"]>0: s["marks"][k]=q["bid"]
    value=equity(s)
    if s["day"]!=day: s["day"]=day; s["day_start"]=value
    # Interruption preserves paper positions; no invented execution for missing quotes.
    all_fresh=all(k in quotes for k in s["positions"])
    if all_fresh:s["peak"]=max(s["peak"],value)
    blocked=s["status"]=="locked" or (all_fresh and (value<=s["peak"]*.90 or value<=s["day_start"]*.97))
    if blocked: s["status"]="locked"
    for k,p in list(s["positions"].items()):
        q=quotes.get(k)
        if not q: continue
        bid=q["bid"]; p["high"]=max(p["high"],bid)
        if p["high"]>=p["entry"]+p["risk"]:
            p["stop"]=max(p["stop"],p["high"]-p["risk"]*1.2)
        reason=None
        if s["status"] in ("locked","closing"): reason="Limite globale / arrêt manuel"
        elif bid<=p["stop"]: reason="Stop suiveur" if p["stop"]>p["initial_stop"] else "Stop loss"
        elif bid>=p["take"]: reason="Take profit"
        elif now>=p["expires"]: reason="Durée maximale"
        if reason:
            px=fee_price(bid,"sell"); gross=p["qty"]*px; fee=gross*FEE; net=gross-fee
            s["cash"]+=net; s["fees"]+=fee; pnl=net-p["budget"]
            events.append(event("VENTE",k,now,reason,price=px,quantity=p["qty"],fee=fee,net=pnl,
                budget=p["budget"],entry=p["entry"],exit_stop=p["stop"],take=p["take"],trade_id=p["id"],
                opened=p["opened"],analysis=p["analysis"],
                review="Bilan : "+reason+". Durée "+str(round((now-p["opened"])/60))+" min ; résultat net "+f"{pnl:+.2f} $ ({pnl/p['budget']*100:+.2f} %)"+". Comparaison au risque prévu : "+f"{pnl/max(.000001,p['qty']*p['risk']):+.2f} R hors friction de référence."+ " Un résultat isolé ne valide pas la stratégie."))
            del s["positions"][k]
    if s["status"]=="closing" and not s["positions"]: s["status"]="stop"
    return events

def enter(s,sym,q,a,now,minimum=None,qty_decimals=8,costmin=0,factor=1.0):
    """factor (0..1) shrinks the size when the news is bad; it can never increase it."""
    if s["status"]!="run" or sym in s["positions"] or len(s["positions"])>=MAX_POS: return None,"Portefeuille / état"
    if any(k not in s["marks"] for k in s["positions"]): return None,"Valorisation incomplète"
    if not a or not a["choice"]: return None,"Pas de signal validé"
    if now-a["bar"]>a["frame"]*60*2 or now<a["bar"]+a["frame"]*60: return None,"Signal périmé ou non clos"
    key=sym+":"+str(a["frame"])
    if s["last_signal"].get(key,0)>=a["bar"]: return None,"Bougie déjà traitée"
    bid,ask=q["bid"],q["ask"]
    if not 0<bid<=ask or (ask-bid)/bid>.005: return None,"Spread trop large"
    px=fee_price(ask,"buy"); f=a["features"]
    if abs(px-f["price"])/f["price"]>.025: return None,"Cours trop éloigné du signal"
    risk=max(1.6*f["atr"],px*.008)
    if risk>=px*.09: return None,"Volatilité excessive"
    val=equity(s); exposure=sum(p["qty"]*s["marks"].get(k,p["entry"]) for k,p in s["positions"].items())
    # Risk includes friction; no leverage, POS_CAP per position, MAX_EXPOSURE aggregate.
    budget=min(s["cash"],val*POS_CAP,max(0,val*MAX_EXPOSURE-exposure),val*.005/(risk/px+2*(FEE+SLIP)))*clamp(factor,0,1)
    qty=math.floor(budget/(px*(1+FEE))*10**qty_decimals)/10**qty_decimals
    gross=qty*px; fee=gross*FEE; budget=gross+fee
    if budget<MIN_TRADE or qty< (minimum or 0) or qty<=0 or gross<costmin: return None,"Taille / minimum incompatible avec le portefeuille"
    a["plan"]={"spread":(ask-bid)/bid,"budget":budget,"risk_target":val*.005,"estimated_risk":qty*risk+budget*2*(FEE+SLIP),"stop_distance":risk,"take_distance":2.3*risk,"reason":"Budget limité par trésorerie, exposition, immobilisation maximale et risque cible."}
    s["cash"]-=budget; s["fees"]+=fee; s["last_signal"][key]=a["bar"]
    stop=px-risk; take=px+2.3*risk; trade_id=sym+"-"+str(int(now*1000))
    p=dict(id=trade_id,qty=qty,entry=px,budget=budget,stop=stop,initial_stop=stop,take=take,risk=risk,high=bid,
           opened=now,expires=now+FRAMES[a["frame"]][1]*a["frame"]*60,analysis=a)
    s["positions"][sym]=p; s["marks"][sym]=bid
    return event("ACHAT",sym,now,a["explanation"],price=px,quantity=qty,fee=fee,budget=budget,
        stop=stop,take=take,trade_id=trade_id,analysis=a),None
