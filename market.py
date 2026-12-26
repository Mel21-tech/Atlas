"""Public market feeds. No authenticated endpoints, no trading credentials."""
import urllib.request, urllib.parse, json, time, math, random, threading
from engine import FRAMES
STABLE={"USD","USDT","USDC","DAI","EURT","EURC","EURQ","EURR","PYUSD","USDG","RLUSD","USDS","USDE","USDQ","USDR","USDD","USD1","TUSD","FDUSD","GUSD","USDP","UST","AUSD","USDUC","TGBP","EUROP"}
# Kept in the catalogue so an open position still gets prices, but never bought.
PEGGED={"SOFID","USDF","USDH","USDM","USAT","MUSD","CUSD","FRAX","LUSD"}
FOREX={"EUR":"Euro","GBP":"Livre sterling","AUD":"Dollar australien","CHF":"Franc suisse","CAD":"Dollar canadien","JPY":"Yen"}
GOLD={"PAXG":"Or (PAX Gold)","XAUT":"Or (Tether Gold)"}
RENAME={"XBT":"BTC","XDG":"DOGE"}
MEMES={"DOGE","SHIB","PEPE","WIF","BONK","FLOKI","TRUMP","MELANIA","FARTCOIN","PENGU","MOG","POPCAT","BRETT","TURBO","MEW","SPX","PNUT","GOAT","MOODENG","GIGA","BABYDOGE","NEIRO","DOGS","BOME","TOSHI","PONKE","MEME","CHILLGUY","USELESS","PUMP","ACT","FWOG","SLERF","MYRO","SAMO","WEN","TITCOIN","TREMP","BODEN","DOG","ANIMECOIN","CAT","HIPPO","SUNDOG"}
NAMES={"BTC":"Bitcoin","ETH":"Ethereum","SOL":"Solana","XRP":"XRP","ADA":"Cardano","DOGE":"Dogecoin","DOT":"Polkadot","LINK":"Chainlink","LTC":"Litecoin","AVAX":"Avalanche","BCH":"Bitcoin Cash","TRX":"Tron","XLM":"Stellar","XMR":"Monero","ATOM":"Cosmos","UNI":"Uniswap","AAVE":"Aave","NEAR":"Near","SUI":"Sui","TON":"Toncoin","HBAR":"Hedera","ALGO":"Algorand","FIL":"Filecoin","ARB":"Arbitrum","OP":"Optimism","SHIB":"Shiba Inu","PEPE":"Pepe","ZEC":"Zcash","ETC":"Ethereum Classic","INJ":"Injective","TAO":"Bittensor","RENDER":"Render","HYPE":"Hyperliquid","ENA":"Ethena","ONDO":"Ondo","APT":"Aptos","BNB":"BNB","KAS":"Kaspa","ICP":"Internet Computer",**FOREX,**GOLD}
def label(base): return NAMES.get(base,base)
class Kraken:
    def __init__(self):self.request_lock=threading.Lock();self.last_request=0.0
    def get(self,endpoint,**p):
        assert endpoint in ("AssetPairs","Ticker","OHLC","Depth")
        url="https://api.kraken.com/0/public/"+endpoint+"?"+urllib.parse.urlencode(p)
        with self.request_lock:
            time.sleep(max(0,1.15-(time.monotonic()-self.last_request)))
            self.last_request=time.monotonic()
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"ATLAS-paper/3.0"}),timeout=12) as res:
                obj=json.load(res)
        if obj.get("error"): raise RuntimeError("Kraken : "+str(obj["error"])[:160])
        return obj["result"]
    def catalog(self):
        data=self.get("AssetPairs"); all_pairs={}
        for k,r in data.items():
            name=r.get("wsname","")
            if "/" not in name or r.get("status","online")!="online": continue
            base,quote=name.split("/",1)
            base=RENAME.get(base,base)
            if quote!="USD" or base in STABLE: continue
            if r.get("aclass_base","currency")!="currency": continue
            if r.get("aclass_quote","currency")!="currency": continue
            all_pairs[k]=dict(symbol=k,name=base+"/"+quote,label=label(base),base=base,quote=quote,category="Devise" if base in FOREX else "Or" if base in GOLD else "Crypto",meme=base in MEMES,pegged=base in PEGGED,shortable=bool(r.get("leverage_sell")),minimum=float(r.get("ordermin",0)),decimals=min(12,int(r.get("lot_decimals",8))),costmin=float(r.get("costmin",0)))
        return all_pairs
    def perps(self):
        """Coins with a perpetual contract on Kraken: they can be traded both ways."""
        with urllib.request.urlopen(urllib.request.Request("https://futures.kraken.com/derivatives/api/v3/tickers",headers={"User-Agent":"ATLAS-paper/8.0"}),timeout=15) as r: d=json.loads(r.read(8_000_000))
        out={RENAME.get(b,b) for t in d.get("tickers",[]) if str(t.get("symbol","")).startswith("PF_") and not t.get("suspended") and t["symbol"].endswith("USD") for b in [t["symbol"][3:-3]]}
        if len(out)<20: raise RuntimeError("Liste des contrats incomplète")
        return out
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
    def depth(self,symbol):
        """Dollars offered within 1 % of the price: (buyers, sellers)."""
        r=next(iter(self.get("Depth",pair=symbol,count=500).values()));mid=(float(r["bids"][0][0])+float(r["asks"][0][0]))/2
        return [sum(float(x[0])*float(x[1]) for x in r[k] if abs(float(x[0])/mid-1)<=.01) for k in ("bids","asks")]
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
        return {k:dict(symbol=k,name=k+"/USD",label=k,base=k,quote="USD",category="Démo",meme=k=="DEMO-F",shortable=True,minimum=0,decimals=8,costmin=0) for k in ("DEMO-A","DEMO-B","DEMO-C","DEMO-D","DEMO-E","DEMO-F")}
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
    def depth(self,symbol): return [50000.,50000.]
    def perps(self): return {"DEMO-"+x for x in "ABCDEF"}
