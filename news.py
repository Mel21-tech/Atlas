"""Headlines for ATLAS: public RSS feeds and a transparent word-list score, replaced by
the AI analyst's reading (analyst.py) for each article it has read.

The news can only make Atlas more careful (smaller size or no entry). It never
creates a signal and never increases a position.
"""
import hashlib, html, math, re, time, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FEEDS=[
    ("aljazeera","Al Jazeera","https://www.aljazeera.com/xml/rss/all.xml","monde"),
    ("npr","NPR World","https://feeds.npr.org/1004/rss.xml","monde"),
    ("fed","Réserve fédérale US","https://www.federalreserve.gov/feeds/press_monetary.xml","economie"),
    ("ecb","Banque centrale européenne","https://www.ecb.europa.eu/rss/press.html","economie"),
    ("cointelegraph","Cointelegraph","https://cointelegraph.com/rss","crypto"),
    ("theblock","The Block","https://www.theblock.co/rss.xml","crypto"),
    ("krakenstatus","Statut Kraken","https://status.kraken.com/history.rss","crypto"),
    ("decrypt","Decrypt","https://decrypt.co/feed","crypto"),
]
KEEP=72*3600
DAY=24*3600

# Weight of tension words (world news).
TENSION={3:r"nuclear (?:strike|attack|weapon|test)\w*|invasion|invades?|declares? war|martial law|coup|airstrikes?|air strikes?|missiles?|bombing|bombs?",
         2:r"war|wars|attacks?|strikes?|killed|troops|blockade|offensive|hostages?|drones?|terror\w*|escalat\w*|clashes|shelling|assassinat\w*",
         1:r"sanctions?|tariffs?|conflict|military|threat\w*|crisis|protests?|unrest|default|cyberattacks?|embargo|recession|emergency"}
CALM=r"ceasefire|truce|peace (?:deal|talks|agreement|plan)|de-escalat\w*|sanctions (?:lifted|eased)|hostages? (?:freed|released)|trade deal"
# Sentiment about an asset.
BAD={2.5:r"hack(?:ed|s|ers?)?|exploit(?:ed|s)?|breach\w*|delist\w*|bankrupt\w*|insolven\w*|rug ?pull|halts? withdrawals|fraud|ponzi|plunges?|crash\w*|collapse\w*",
     1.5:r"lawsuit|sues?|sued|charged|probe|investigat\w*|ban|bans|banned|sell-?off|liquidat\w*|outage|scam|crackdown|reject\w*|tumbles?|slumps?",
     .7:r"falls?|drops?|slides?|sinks?|losses|loses|fears?|warns?|outflows?|bearish|declin\w*|weak\w*|cuts?|downgrad\w*|degraded"}
GOOD={1.5:r"approv\w*|etf inflows?|record high|all-time high|surges?|soars?|wins?|breakthrough",
      .7:r"rises?|gains?|jumps?|rall(?:y|ies)|inflows?|bullish|adopts?|launch\w*|partners?\w*|upgrade\w*|rebounds?|recover\w*|buys?|purchase\w*|expands?"}
CRITICAL=r"hack(?:ed|s)?|exploit(?:ed|s)?|breach|delist\w*|bankrupt\w*|insolven\w*|rug ?pull|halts? withdrawals"

COUNTRIES={
    "États-Unis":r"U\.?S\.?|USA|United States|America|American|Washington|Trump|White House|Pentagon|Fed|FOMC",
    "Chine":r"China|Chinese|Beijing|Xi Jinping","Taïwan":r"Taiwan\w*|Taipei","Russie":r"Russia\w*|Moscow|Kremlin|Putin",
    "Ukraine":r"Ukrain\w*|Kyiv|Zelensky\w*","Iran":r"Iran\w*|Tehran|Hormuz","Israël":r"Israel\w*|Netanyahu|Tel Aviv",
    "Palestine":r"Palestin\w*|Gaza|West Bank|Hamas","Liban":r"Leban\w*|Hezbollah|Beirut","Syrie":r"Syria\w*|Damascus",
    "Yémen":r"Yemen\w*|Houthi\w*|Red Sea","Arabie saoudite":r"Saudi\w*|Riyadh","Turquie":r"Turkey|Turkish|Türkiye|Ankara|Erdogan",
    "Inde":r"India|Indian|New Delhi|Modi","Pakistan":r"Pakistan\w*|Islamabad","Japon":r"Japan\w*|Tokyo",
    "Corée du Nord":r"North Korea\w*|Pyongyang","Corée du Sud":r"South Korea\w*|Seoul",
    "Zone euro":r"ECB|Eurozone|Euro area|euro|Europe|European|EU|Brussels|Lagarde|Governing Council","France":r"France|French|Paris|Macron",
    "Allemagne":r"German\w*|Berlin","Royaume-Uni":r"UK|U\.K\.|Britain|British|England|London","Australie":r"Australia\w*|Canberra|Sydney|RBA",
    "Venezuela":r"Venezuela\w*|Caracas|Maduro","Brésil":r"Brazil\w*","Soudan":r"Sudan\w*|Khartoum","Canada":r"Canad\w*|Ottawa",
}
ZONES={"EUR":("Zone euro","France","Allemagne"),"GBP":("Royaume-Uni",),"AUD":("Australie",),"CAD":("Canada",),"JPY":("Japon",)}
ALIASES={"BTC":r"bitcoin(?! cash)|btc","ETH":r"ethereum(?! classic)|ether|eth","SOL":r"solana|sol","XRP":r"xrp|ripple","ADA":r"cardano","DOGE":r"dogecoin|doge",
    "LINK":r"chainlink","LTC":r"litecoin","AVAX":r"avalanche","BCH":r"bitcoin cash","TRX":r"tron|trx","XLM":r"stellar","XMR":r"monero","DOT":r"polkadot",
    "UNI":r"uniswap","AAVE":r"aave","SUI":r"sui","TON":r"toncoin","HBAR":r"hedera","SHIB":r"shiba inu","ZEC":r"zcash","ETC":r"ethereum classic","TAO":r"bittensor",
    "HYPE":r"hyperliquid","ENA":r"ethena","ARB":r"arbitrum","OP":r"optimism","BNB":r"bnb|binance coin","NEAR":r"near protocol","PAXG":r"gold","XAUT":r"gold"}
THIRD_PARTY={"BTC","ETH","PAXG","XAUT"}
# Capital-letter words in headlines that are not coins.
NOT_COINS={"AI","US","USA","UK","UN","EU","SEC","ETF","ETFS","CEO","DOJ","FBI","NATO","IRS","FED","DEX","NFT","DAO","API","CFTC","IPO","GDP","CPI","ECB","IMF","NASA","WHO","THE","AND","TOP","NEW","GAS","ONE","ALL","FOR","NOT","ACT"}
def _rx(pattern,flags=re.I): return re.compile(r"(?<![\w-])(?:"+pattern+r")(?![\w-])",flags)
TENSION_RX=[(w,_rx(p)) for w,p in TENSION.items()]
BAD_RX=[(w,_rx(p)) for w,p in BAD.items()]
GOOD_RX=[(w,_rx(p)) for w,p in GOOD.items()]
CALM_RX=_rx(CALM);CRITICAL_RX=_rx(CRITICAL)
COUNTRY_RX={k:_rx(p,0) for k,p in COUNTRIES.items()}
ALIAS_RX={k:_rx(p) for k,p in ALIASES.items()}

def tension_of(title):
    if CALM_RX.search(title): return 0.0
    return float(max((w for w,rx in TENSION_RX if rx.search(title)),default=0))
def mood_of(title):
    bad=max((w for w,rx in BAD_RX if rx.search(title)),default=0)
    good=max((w for w,rx in GOOD_RX if rx.search(title)),default=0)
    return round(good-bad,2)

def parse(raw,source,kind,now):
    """Read one RSS document. Documents with a DTD are refused (entity bombs)."""
    if len(raw)>4_000_000: raise ValueError("flux trop volumineux")
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw: raise ValueError("flux refusé (DTD)")
    out=[]
    for item in ET.fromstring(raw.lstrip()).iter("item"):
        title=html.unescape(" ".join((item.findtext("title") or "").split()))[:240]
        link=(item.findtext("link") or "").strip()
        try: t=parsedate_to_datetime(item.findtext("pubDate") or "").timestamp()
        except (TypeError,ValueError,IndexError): continue
        if not title or t>now+3600 or now-t>KEEP: continue
        text=" ".join(html.unescape(re.sub(r"<[^>]*>"," ",html.unescape(item.findtext("description") or ""))).split())[:500]
        out.append(dict(text=text,id=hashlib.sha256((source+title).encode()).hexdigest()[:24],t=min(t,now),source=source,kind=kind,title=title,
            link=link if link.startswith("https://") else "",tension=tension_of(title),mood=mood_of(title),
            countries=[c for c,rx in COUNTRY_RX.items() if rx.search(title)]))
    return out
def download(url):
    req=urllib.request.Request(url,headers={"User-Agent":"ATLAS-paper/3.0 (personal headline reader)","Accept":"application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req,timeout=15) as r: return r.read(4_000_001)

def apply(item,ai):
    """The analyst's understanding replaces the word list for this article."""
    item["ai"]=ai;item["tension"]=float(ai["tension"]);item["mood"]=round(ai["crypto"]*.9,2);return item
def mood_on(i,base):
    a=i.get("ai");return a["assets"].get(base,0)*.9 if a else i["mood"]
def grave(i,base):
    """Did something serious happen to this very asset?"""
    a=i.get("ai");return a["assets"].get(base,0)<=-3 if a else base not in THIRD_PARTY and bool(CRITICAL_RX.search(i["title"]))
def _mean(items,value,now,half=8*3600):
    ws=[.5**((now-i["t"])/half) for i in items]
    return sum(w*value(i) for w,i in zip(ws,items))/sum(ws) if items else 0.0
def climate(items,history,now):
    """World tension now, compared with its own recent average once two days are known."""
    recent=[i for i in items if now-i["t"]<=DAY]
    world=[i for i in recent if i["kind"]=="monde"]
    tension=_mean(world,lambda i:i["tension"]/3,now)
    past=[v for t,v in history if now-t<=14*DAY]
    base=sum(past)/len(past) if len(past)>=48 else .30
    ratio=tension/max(base,.05)
    level="Inconnu" if len(world)<5 else "Extrême" if tension>=.40 and ratio>=1.6 else "Tendu" if tension>=.22 and ratio>=1.2 else "Normal"
    crypto=[i for i in recent if i["kind"]=="crypto"]
    countries=[]
    for name in COUNTRIES:
        hit=[i for i in recent if name in i["countries"] and i["kind"]!="crypto"]
        if hit: countries.append(dict(name=name,count=len(hit),tension=round(_mean(hit,lambda i:i["tension"]/3,now),3),title=max(hit,key=lambda i:(i["tension"],i["t"]))["title"]))
    countries.sort(key=lambda c:(c["tension"]*math.sqrt(c["count"]),c["count"]),reverse=True)
    return dict(level=level,tension=round(tension,3),baseline=round(base,3),learned=len(past)>=48,
        mood=round(_mean(crypto,lambda i:i["mood"],now),2) if len(crypto)>=4 else None,count=len(recent),countries=countries[:8])

def about(items,base,category):
    return [i for i in items if "ai" in i and base in i["ai"]["assets"]]+by_words([i for i in items if "ai" not in i],base,category)
def by_words(items,base,category):
    if category=="Devise":
        zones=ZONES.get(base,())
        return [i for i in items if i["kind"]!="crypto" and any(z in i["countries"] for z in zones)]
    rx=ALIAS_RX.get(base)
    if not rx:
        if len(base)<3 or base in NOT_COINS: return []
        rx=_rx(re.escape(base),0)  # ticker, capital letters only
    return [i for i in items if i["kind"] in (("economie","crypto") if category=="Or" else ("crypto",)) and rx.search(i["title"])]

def assess(items,world,base,category,now):
    """Verdict for one asset: block, size factor and the headlines that explain it."""
    mine=sorted((i for i in about(items,base,category) if now-i["t"]<=DAY),key=lambda i:i["t"],reverse=True)
    # "Bitcoin wallet provider breached" concerns a company, not Bitcoin itself.
    if base in THIRD_PARTY: mine=[i for i in mine if "ai" in i or not CRITICAL_RX.search(i["title"])]
    score=sum(mood_on(i,base)*.5**((now-i["t"])/(8*3600)) for i in mine)
    critical=[i for i in mine if grave(i,base)] if category!="Devise" else []
    factor,block,reasons,own=1.0,False,[],False
    if critical: block=True;reasons.append("alerte grave sur cet actif")
    elif score<=-2.5 and len(mine)>=2: block=True;reasons.append("actualité très négative sur cet actif")
    elif score<=-1: factor*=.5;reasons.append("actualité plutôt négative sur cet actif")
    own=block
    if category=="Devise":
        zones=[c for c in world["countries"] if c["name"] in ZONES.get(base,()) and c["count"]>=3 and c["tension"]>=.5]
        if zones: factor*=.5;reasons.append("tensions en "+zones[0]["name"])
    # Gold is usually sought when tension rises, so world tension does not penalise it.
    if category!="Or":
        if world["level"]=="Extrême": block=True;reasons.append("tension mondiale extrême")
        elif world["level"]=="Tendu": factor*=.5;reasons.append("contexte mondial tendu")
    if category=="Crypto" and world["mood"] is not None and world["mood"]<=-1: factor*=.75;reasons.append("ambiance crypto très négative")
    tone="négative" if block or score<=-1 else "positive" if score>=1 else "neutre"
    known=world["count"]>0
    text=("Actualité "+tone+(" : "+", ".join(reasons) if reasons else "")+".") if known else "Actualités indisponibles : non prises en compte."
    return dict(own_block=own and known,hot=[c["name"] for c in world["countries"][:3]],known=known,block=block and known,factor=factor if known else 1.0,score=round(score,2),tone=tone if known else "inconnue",level=world["level"],text=text,
        titles=[dict(title=i["title"],source=i["source"],t=i["t"],link=i["link"],resume=(i.get("ai") or {}).get("resume","")) for i in (critical+[m for m in mine if m not in critical])[:3]])
