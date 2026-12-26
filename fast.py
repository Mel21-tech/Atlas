"""Fast trades on 1 h candles, next to the long trends.

Only the two rules that gained in each of the four periods 2021-2025 are still traded
(the second one with a small stake: it lost a little in 2025-2026);
the others stay in RULES to read old trades (see LISEZ-MOI.md, version 8.1).
Rules chosen on 408 perpetual contracts, 2020 to May 2025, delisted coins included, on the 30
most traded at each moment, taker fees, slippage and funding paid (see LISEZ-MOI.md).
The same rule() serves the live engine and the test on past prices.
"""
import math
from array import array
from collections import deque
import engine as E

FRAME=60
MARKETS=30           # most traded markets of the last 24 h
POS=20               # fast positions at the same time
SPARK_POS=5          # of which "éclair" trades have their own places
NOTIONAL=3.0         # total size of the fast positions, times the portfolio
LEVER=5.0            # margin only: the loss at the stop does not change
RISK=2.0             # dollars lost at the stop
SMALL=1.0            # the same, for the rules that did not gain everywhere
SPARK_RISK=1.0
DROP="Cassure rapide à la baisse"
STRONG="Crypto en forme"
DIP="Repli dans la hausse"
REBOUND="Rebond en cours"
SPARK_UP="Éclair à la hausse"
SPARK_DOWN="Éclair à la baisse"
# name: (side, stop, target in stops, hours at most, dollars at risk)
RULES={DROP:(-1,4,2,72,RISK),STRONG:(1,3,3,72,SMALL),DIP:(1,5,1,24,SMALL),REBOUND:(1,4,2,72,SMALL),SPARK_UP:(1,3,2,6,SPARK_RISK),SPARK_DOWN:(-1,3,2,6,SPARK_RISK)}
SPARKS=(SPARK_UP,SPARK_DOWN)
WHY={DROP:"le Bitcoin est faible et le prix vient de casser un plancher récent",REBOUND:"le Bitcoin rebondit et cette crypto solide vient de dépasser son plus haut de 24 h",STRONG:"cette crypto monte bien plus vite que le Bitcoin et vient de dépasser son plus haut de 7 jours",
    DIP:"le prix a reculé en 24 h alors que la tendance reste haussière",SPARK_UP:"le prix vient de bondir en une heure dans le sens de la tendance",SPARK_DOWN:"le prix vient de chuter en une heure dans le sens de la tendance"}
def rule(f):
    """First matching rule, best one first."""
    if not f["btc50"] and f["price"]<f["low24" if f["btc7"] else "low72"]: return DROP
    if f["btc50"] and f["btc7"] and f["up50"] and f["day"]<-1: return DIP
    if f["btc50"] and f["btc7"] and f["up50"] and f["hour"]>2.5: return SPARK_UP
    if not f["btc50"] and not f["btc7"] and not f["up50"] and f["hour"]<-2.5: return SPARK_DOWN
def series(rows,mean50=None):
    """Features at every hour. rows: [t,o,h,l,c,v]. mean50: 50-day mean when rows are too short."""
    n=len(rows);out=[None]*n;ln=[math.log(r[4]) for r in rows];lo=deque();hi=deque();sq=s50=s7=0.0;r2=[0.0]*n
    for i in range(n):
        if i: r2[i]=(ln[i]-ln[i-1])**2
        sq+=r2[i]-(r2[i-168] if i>=168 else 0);s50+=ln[i]-(ln[i-1200] if i>=1200 else 0);s7+=ln[i]-(ln[i-168] if i>=168 else 0)
        # lo, hi: extremes of the previous candles only
        while lo and lo[0]<i-72: lo.popleft()
        while hi and hi[0]<i-168: hi.popleft()
        m50=math.log(mean50) if mean50 else s50/1200 if i>=1199 else None
        if i>=169 and m50 is not None and sq>168e-8:
            v=math.sqrt(sq/168);c=rows[i][4]
            out[i]=dict(price=c,vol=v,atr=v*c,low72=rows[lo[0]][3],low24=min(r[3] for r in rows[i-24:i]),high24=max(r[2] for r in rows[i-24:i]),high168=rows[hi[0]][2],hour=(ln[i]-ln[i-1])/v,day=(ln[i]-ln[i-24])/v/24**.5,week=ln[i]-ln[i-168],up50=ln[i]>m50,up7=ln[i]>s7/168)
        while lo and rows[lo[-1]][3]>=rows[i][3]: lo.pop()
        lo.append(i)
        while hi and rows[hi[-1]][2]<=rows[i][2]: hi.pop()
        hi.append(i)
    return out
def join(f,btc): return dict(f,btc50=btc["up50"],btc7=btc["up7"],strength=(f["week"]-btc["week"])/f["vol"]/168**.5)

def held(s): return {k:p for k,p in s["positions"].items() if p.get("fast")}
def analysis(name,f,bar,now,chart):
    side,stop,take,hours,risk=RULES[name];short=side<0
    return dict(frame=FRAME,style="Éclair" if name in SPARKS else "Rapide",choice=name,setup=None,level=f["price"],bar=int(bar),at=now,features=f,models=[],prob=None,
        evidence=["Déclencheur : "+WHY[name]+"."],cautions=["Le test sur le passé perd un peu avec cette règle : mise minuscule."] if name in SPARKS else ["Un gain passé ne garantit rien."],
        explanation=WHY[name][:1].upper()+WHY[name][1:]+".",chart=chart)
def enter(s,sym,q,a,now,minimum=0,decimals=8,costmin=0):
    """Open at the market with a fixed loss at the stop. Returns (event, None) or (None, reason)."""
    name=a["choice"];side,stop_n,take_n,hours,risk=RULES[name];short=side<0;mine=held(s);spark=name in SPARKS
    if s["status"]!="run" or sym in s["positions"]: return None,"position déjà ouverte ou moteur en pause"
    if sum((p["analysis"]["choice"] in SPARKS)==spark for p in mine.values())>=(SPARK_POS if spark else POS): return None,"assez de trades rapides ouverts"
    if s["last_signal"].get(sym+":60",0)>=a["bar"]: return None,"bougie déjà traitée"
    bid,ask=q["bid"],q["ask"];f=a["features"]
    if not 0<bid<=ask or (ask-bid)/bid>.002: return None,"écart achat-vente trop large pour un trade rapide"
    px=E.fee_price(bid,"sell") if short else E.fee_price(ask,"buy")
    if abs(math.log(px/f["price"]))>1.5*f["vol"]: return None,"le prix a déjà trop bougé depuis le signal"
    d=stop_n*f["vol"]
    if not .002<d<.25: return None,"marché trop calme ou trop agité"
    value=E.equity(s);size=risk/(d+2*(E.FEE+E.SLIP))
    if sum(p["qty"]*p["entry"] for p in mine.values())+size>NOTIONAL*value: return None,"assez d'argent engagé en trades rapides"
    lev=min(LEVER,E.LEV_ROOM/d);qty=math.floor(size/px*10**decimals)/10**decimals;gross=qty*px;fee=gross*E.FEE;margin=gross/lev;budget=margin+fee
    if qty<=0 or qty<(minimum or 0) or gross<costmin: return None,"taille trop petite pour Kraken"
    if budget>s["cash"]: return None,"plus assez d'argent disponible"
    stop=px*(1-side*d);take=px*(1+side*take_n*d);trade=sym+"-"+str(int(now*1000))
    s["cash"]-=budget;s["fees"]+=fee;s["last_signal"][sym+":60"]=a["bar"]
    p=dict(id=trade,fast=True,qty=qty,entry=px,budget=budget,stop=stop,initial_stop=stop,take=take,risk=px*d,high=bid,low=ask,opened=now,expires=now+hours*3600,trail=None,side="short" if short else "long",
        owed=0.0,margin=margin,lev=1,margin_lev=lev,order=E.order_name("market",short),analysis=a)
    s["positions"][sym]=p;s["marks"][sym]=ask if short else bid
    return E.event("ACHAT",sym,now,a["explanation"],price=px,quantity=qty,fee=fee,budget=budget,stop=stop,take=take,trade_id=trade,side=p["side"],order=p["order"],lev=1,fast=True,hours=hours,size=gross,analysis=a),None

# --- test on past prices -------------------------------------------------
class Rows:
    """Candles in compact arrays: two years of 90 markets must fit in a small server."""
    def __init__(self,rows): self.a=[array("d",(r[k] for r in rows)) for k in range(1,5)]
    def __len__(self): return len(self.a[0])
    def __getitem__(self,i): return (0,self.a[0][i],self.a[1][i],self.a[2][i],self.a[3][i],0)
def pack(first,rows,feats,flow,btc):
    """(first hour, candles, {index: (rule, volatility)}, dollars traded in 24 h)"""
    sig={}
    for i,f in enumerate(feats):
        b=btc.get(first+i);name=rule(join(f,b)) if f and b else None
        if name: sig[i]=(name,f["vol"])
    return first,Rows(rows),sig,array("d",flow)
def run(markets,start,names=tuple(RULES),limits=None,cost=None,top=MARKETS,lots=1.0):
    """markets: {symbol: pack()} on one hourly clock. One shared portfolio, as live."""
    cost=2*(E.FEE+E.SLIP) if cost is None else cost;eq=peak=E.START;day0=eq;pos={};done=[];curve=[];draw=0.0;end=max(a+len(r) for a,r,_,_ in markets.values());status="run";locks=[0,None]
    for t in range(start,end-1):
        for sym in list(pos):
            p=pos[sym];a,rows,_,_=markets[sym];i=t-a;side=p["side"];x=None;why=None
            if i>=len(rows): x=rows[-1][4];why="fin des données"
            else:
                _,o,h,l,c,_=rows[i]
                if side*(o-p["stop"])<=0:x,why=o,"stop"
                elif side*((l if side>0 else h)-p["stop"])<=0:x,why=p["stop"],"stop"
                elif side*((h if side>0 else l)-p["take"])>=0:x,why=p["take"],"objectif"
                elif t+1>=p["end"]:x,why=c,"durée"
            if x is not None:
                net=p["size"]*(side*(x/p["entry"]-1)-cost-E.BORROW*(1+(t-p["t"])//4));eq+=net;done.append((t,net,p["name"],sym,t+1-p["t"],why));del pos[sym]
        live=eq+sum(p["size"]*p["side"]*(rows[t-a][4]/p["entry"]-1) for s_,p in pos.items() for a,rows,_,_ in (markets[s_],) if t-a<len(rows))
        if t%24==22: day0=live;status="run" if status=="day" else status
        peak=max(peak,live);draw=max(draw,1-live/peak)
        if t%24==0: curve.append((t*3600,live))
        if limits and status=="run" and (live<=day0*(1-limits[0]) or live<=peak*(1-limits[1])):
            status="total" if live<=peak*(1-limits[1]) else "day";locks[0]+=1
            if status=="total":locks[1]=t*3600
            for sym,p in list(pos.items()):
                a,rows,_,_=markets[sym];net=p["size"]*(p["side"]*(rows[min(t-a,len(rows)-1)][4]/p["entry"]-1)-cost);eq+=net;done.append((t,net,p["name"],sym,t+1-p["t"],"limite"));del pos[sym]
        if status!="run": continue
        flow=sorted(((m[3][t-m[0]],k) for k,m in markets.items() if 0<=t-m[0]<len(m[1])-1),reverse=True)[:top]
        for _,sym in flow:
            a,rows,sig,_=markets[sym];hit=sig.get(t-a)
            if sym in pos or not hit or hit[0] not in names: continue
            name,vol=hit
            side,sn,tn,hours,risk=RULES[name];d=sn*vol;spark=name in SPARKS
            if not .002<d<.25 or sum((p["name"] in SPARKS)==spark for p in pos.values())>=(SPARK_POS if spark else POS): continue
            size=risk*lots/(d+cost)
            if sum(p["size"] for p in pos.values())+size>NOTIONAL*live: continue
            e=rows[t-a+1][1];pos[sym]=dict(side=side,entry=e,stop=e*(1-side*d),take=e*(1+side*tn*d),end=t+1+hours,size=size,name=name,t=t+1)
    return dict(done=done,curve=curve,net=eq-E.START,drawdown=draw,locks=locks)
def report(r,start,name):
    d=r["done"];w=sum(x[1]>0 for x in d);days=max(1,(r["curve"][-1][0]-r["curve"][0][0])/86400);mid=(r["curve"][0][0]+r["curve"][-1][0])/7200
    return dict(name=name,count=len(d),per_day=len(d)/days,net=r["net"],win=w/len(d) if d else None,drawdown=r["drawdown"],halves=[sum(x[1] for x in d if (x[0]>=mid)==k) for k in (False,True)],average=sum(x[1] for x in d)/len(d) if d else None,
        hours=sum(x[4] for x in d)/len(d) if d else None,rules=[[k,sum(x[2]==k for x in d),sum(x[1] for x in d if x[2]==k)] for k in RULES if any(x[2]==k for x in d)],locks=r["locks"][0],lock_at=r["locks"][1])
