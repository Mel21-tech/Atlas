"""Public market feeds. No authenticated endpoints, no trading credentials."""
import urllib.request, urllib.parse, json, time, math, random, threading
from engine import FRAMES
class Kraken:
    def __init__(self):self.request_lock=threading.Lock();self.last_request=0.0
    def get(self,endpoint,**p):
        assert endpoint in ("AssetPairs","Ticker","OHLC")
        url="https://api.kraken.com/0/public/"+endpoint+"?"+urllib.parse.urlencode(p)
        with self.request_lock:
            time.sleep(max(0,1.15-(time.monotonic()-self.last_request)))
            self.last_request=time.monotonic()
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"ATLAS-paper/2.0"}),timeout=12) as res:
                obj=json.load(res)
        if obj.get("error"): raise RuntimeError("Kraken : "+str(obj["error"])[:160])
        return obj["result"]
    def catalog(self):
        data=self.get("AssetPairs"); all_pairs={}
        for k,r in data.items():
            name=r.get("wsname","")
            if "/" not in name or r.get("status","online")!="online": continue
            base,quote=name.split("/",1)
            if quote!="EUR" or base in ("EUR","USD","USDT","USDC","DAI","EURT","EURC","GBP","CAD","AUD","CHF","JPY","PYUSD","USDG","RLUSD"): continue
            if r.get("aclass_base","currency")!="currency": continue
            if r.get("aclass_quote","currency")!="currency": continue
            all_pairs[k]=dict(symbol=k,name=name,base=base,quote=quote,category="Crypto",minimum=float(r.get("ordermin",0)),decimals=min(12,int(r.get("lot_decimals",8))),costmin=float(r.get("costmin",0)))
        return all_pairs
    def quotes(self,cat):
        data=self.get("Ticker"); out={}
        for k,r in data.items():
            if k not in cat: continue
            try:
                bid,ask,last=float(r["b"][0]),float(r["a"][0]),float(r["c"][0])
                volume=float(r["v"][1])*float(r["p"][1])
                if 0<bid<=ask and last>0 and all(map(math.isfinite,(bid,ask,last,volume))):
                    out[k]=dict(bid=bid,ask=ask,last=last,volume=volume,at=time.time())
            except (KeyError,ValueError,TypeError,IndexError): continue
        return out
    def bars(self,symbol,frame):
        result=self.get("OHLC",pair=symbol,interval=frame)
        raw=next(v for k,v in result.items() if k!="last")
        # Last Kraken row is current, not committed. Strictly use closed bars.
        rows=[[int(r[0]),float(r[1]),float(r[2]),float(r[3]),float(r[4]),float(r[6])] for r in raw[:-1]]
        return validate(rows,frame)
def validate(rows,frame):
    if len(rows)<50: raise ValueError("Historique insuffisant")
    if len(rows)>50000: raise ValueError("Historique trop long")
    prev=None
    for t,o,h,l,c,v in rows:
        if not all(map(math.isfinite,(t,o,h,l,c,v))) or not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
            raise ValueError("Données OHLCV invalides")
        if prev is not None and t-prev!=frame*60: raise ValueError("Bougies discontinues")
        prev=t
    return rows
class Demo:
    """Synthetic feed, never mixed with market data or real prices."""
    def catalog(self):
        return {k:dict(symbol=k,name=k+"/EUR",base=k,quote="EUR",category="Démo",minimum=0,decimals=8,costmin=0) for k in ("DEMO-A","DEMO-B","DEMO-C","DEMO-D","DEMO-E","DEMO-F")}
    def series(self,symbol,frame):
        now=int(time.time()//(frame*60))*(frame*60); start=now-720*frame*60
        seed=sum(ord(c) for c in symbol)
        rows=[]
        def price(t): 
            i=t/900; return (20+seed%100)*math.exp(.00002*(i%1000)+.025*math.sin(i/15+seed)+.015*math.sin(i/4+seed))
        for t in range(start,now,frame*60):
            o,c=price(t),price(t+frame*60); rng=random.Random(t+seed)
            rows.append([t,o,max(o,c)*(1+rng.random()*.001),min(o,c)*(1-rng.random()*.001),c,1000+rng.random()*1500])
        return rows
    def quotes(self,cat):
        out={}
        for k in cat:
            p=self.series(k,15)[-1][4]
            out[k]=dict(bid=p*.9997,ask=p*1.0003,last=p,volume=500000,at=time.time())
        return out
    def bars(self,symbol,frame): return self.series(symbol,frame)
