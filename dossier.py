"""The file Atlas must complete before any order: eleven checks, twelve with the AI analyst, each with a plain sentence.

Rule: one blocking point, one missing piece of information or more than three
warnings, and nothing is sent.
"""
import json, os, re, html, time, urllib.parse, urllib.request
import engine as E

def compact(v):
    for n,u in ((1e12," billions"),(1e9," milliards"),(1e6," millions")):
        if v>=n: return f"{v/n:.1f}".replace(".",",")+u+" $"
    return f"{v:,.0f}".replace(",", " ")+" $"

class Sources:
    """Project facts (CoinGecko keyless API, a few calls a day, credited on the page)
    and the Fear & Greed index (alternative.me). Cached in the database."""
    BASE="https://api.coingecko.com/api/v3/"
    def __init__(self,store):
        self.store=store;self.coins=store.get("coins",{});self.fear=store.get("fear",{});self.details=store.get("projects",{});self.tried={};self.last_call=0;self.error=""
    def get(self,url):
        head={"User-Agent":"ATLAS-paper/5.0 (personal simulation)","Accept":"application/json"}
        if url.startswith(self.BASE):
            time.sleep(max(0,13-(time.time()-self.last_call)));self.last_call=time.time()  # about 5 calls a minute allowed
            if os.getenv("COINGECKO_KEY"): head["x-cg-demo-api-key"]=os.environ["COINGECKO_KEY"]
        with urllib.request.urlopen(urllib.request.Request(url,headers=head),timeout=15) as r: return json.loads(r.read(6_000_000))
    def due(self,key,at,every):
        now=time.time()
        if now-at<every or now-self.tried.get(key,0)<900: return False
        self.tried[key]=now;return True
    def refresh(self):
        """Runs in its own thread."""
        if self.due("fear",self.fear.get("at",0),4*3600):
            try:
                d=self.get("https://api.alternative.me/fng/?limit=1")["data"][0];v=int(d["value"])
                if 0<=v<=100: self.fear=dict(value=v,at=time.time());self.store.put("fear",self.fear)
            except Exception as e: self.error="Peur et avidité : "+str(e)[:80]
        if self.due("coins",self.coins.get("at",0),12*3600):
            try:
                out={}
                for page in (1,2):
                    for c in self.get(self.BASE+"coins/markets?"+urllib.parse.urlencode(dict(vs_currency="usd",order="market_cap_desc",per_page=250,page=page))):
                        out.setdefault(str(c["symbol"]).upper(),{k:c.get(k) for k in ("id","name","current_price","market_cap","market_cap_rank","fully_diluted_valuation","ath_change_percentage","atl_date","ath_date")})
                if len(out)>100: self.coins=dict(at=time.time(),list=out);self.store.put("coins",self.coins);self.error=""
            except Exception as e: self.error="CoinGecko : "+str(e)[:80]
    def project(self,base,price):
        """Facts for one coin, or a string saying why there are none."""
        if time.time()-self.coins.get("at",0)>3*86400: return "fiche du projet pas encore téléchargée"
        c=self.coins["list"].get(base)
        if not c or not c.get("market_cap"): return None
        # Two coins can share a ticker: the price must match.
        if not c["current_price"] or abs(c["current_price"]/price-1)>.25: return "fiche du projet incertaine (prix différent)"
        d=self.details.get(c["id"])
        if (not d or time.time()-d["at"]>14*86400) and time.time()-self.tried.get(c["id"],0)>6*3600:
            self.tried[c["id"]]=time.time()
            try:
                x=self.get(self.BASE+"coins/"+urllib.parse.quote(c["id"])+"?localization=false&tickers=false&market_data=false&community_data=false&developer_data=true&sparkline=false")
                text=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",(x.get("description") or {}).get("en") or "")).split())
                d=dict(at=time.time(),born=x.get("genesis_date"),categories=[str(k)[:40] for k in (x.get("categories") or []) if k][:3],text=text[:320],commits=(x.get("developer_data") or {}).get("commit_count_4_weeks"))
                self.details[c["id"]]=d;self.store.put("projects",self.details)
            except Exception as e: self.error="CoinGecko : "+str(e)[:80]
        return dict(c,detail=d)

def build(side,sym,meta,a,quote,book,sources,news,market_up,guard,replay,lost,positions,now,demo=False,opinion=None,lev=1):
    short=side=="short";f=a["features"];out=[]
    def add(name,status,text): out.append(dict(name=name,status=status,text=text))
    price=f["price"];atr=f["atr"]/price
    add("Graphique 4 h","ok",("Prix sous" if short else "Prix au-dessus de")+f" sa moyenne sur 200 bougies, mouvement moyen {atr*100:.1f} % par bougie. ".replace(".",",",1)+("Plus bas de 10 jours" if short else "Plus haut de 20 jours")+(" cassé." if a["choice"] else " tout proche, pas encore cassé."))
    d=f.get("sma50d")
    if not d: add("Tendance sur 50 jours","manque","Pas assez d'historique.")
    else: good=price<d if short else price>d;add("Tendance sur 50 jours","ok" if good else "bloque",f"Prix {abs(price/d-1)*100:.1f} % ".replace(".",",")+("sous" if price<d else "au-dessus de")+" sa moyenne sur 50 jours"+("." if good else ", à contre-sens du trade."))
    if market_up is None: add("Marché global","manque","Tendance du Bitcoin pas encore connue.")
    elif short: add("Marché global","bloque" if market_up else "ok","Bitcoin au-dessus de sa moyenne sur 100 jours : pas de pari à la baisse." if market_up else "Bitcoin sous sa moyenne sur 100 jours.")
    else: add("Marché global","ok" if market_up else "bloque" if guard else "prudence","Bitcoin "+("au-dessus de" if market_up else "sous")+" sa moyenne sur 100 jours.")
    fear=sources.fear if sources else {}
    if demo: add("Humeur des investisseurs","ok","Démonstration : non mesurée.")
    elif now-fear.get("at",0)>48*3600: add("Humeur des investisseurs","manque","Indice peur et avidité indisponible.")
    else:
        v=fear["value"];risky=v<=20 or v>=80
        add("Humeur des investisseurs","ok",f"Indice peur et avidité : {v} sur 100."+((" Panique." if v<=20 else " Euphorie.")+" Pour info : ça n'annonce pas la suite de façon fiable." if risky else ""))
    if demo: add("Actualité","ok","Démonstration : actualités coupées.");add("Géopolitique","ok","Démonstration : non mesurée.")
    elif not news["known"]: add("Actualité","manque","Aucun titre récent.");add("Géopolitique","manque","Aucun titre récent.")
    else:
        n=len(news["titles"]);head=f"{n} titre{'s' if n>1 else ''} récent{'s' if n>1 else ''} sur cet actif, ton "+news["tone"]+"." if n else "Aucun titre récent sur cet actif parmi les sources suivies."
        if n: head+=" « "+news["titles"][0]["title"][:110]+" »"
        if short: status="prudence" if news["score"]>=1 else "ok"
        else: status="bloque" if news.get("own_block") else "prudence" if news["score"]<=-1 else "ok"
        add("Actualité",status,head)
        lv=news["level"];hot=", ".join(news.get("hot",[]))
        add("Géopolitique",{"Extrême":"bloque","Tendu":"ok" if short or meta["category"]=="Or" else "prudence","Inconnu":"manque"}.get(lv,"ok") if not (lv=="Extrême" and meta["category"]=="Or" and not short) else "ok","Tension mondiale "+{"Extrême":"extrême","Tendu":"élevée","Normal":"habituelle","Inconnu":"inconnue"}[lv]+(" ; pays les plus cités : "+hot if hot else "")+".")
    if demo: add("Fiche du projet","ok","Démonstration : actif inventé.")
    elif meta["category"]=="Devise": add("Fiche du projet","ok",meta["label"]+" : devise d'État.")
    else:
        p=sources.project(meta["base"],price) if sources else "fiche indisponible"
        if p is None: add("Fiche du projet","bloque","Projet absent des 500 premières cryptos : trop petit ou trop peu connu.")
        elif isinstance(p,str): add("Fiche du projet","manque",p[:1].upper()+p[1:]+".")
        else:
            cap=p["market_cap"];det=p.get("detail") or {};dil=(p.get("fully_diluted_valuation") or cap)/cap
            t=f"{p['name']}, n° {p['market_cap_rank']} mondial, vaut {compact(cap)}"
            if det.get("born"): t+=", né en "+str(det["born"])[:4]
            if det.get("categories"): t+=". Domaine : "+", ".join(det["categories"])
            t+=f". À {abs(p.get('ath_change_percentage') or 0):.0f} % sous son record"
            warn=[]
            if cap<150e6: warn.append("petit projet, facile à manipuler")
            if dil>3 and not short: warn.append("beaucoup de jetons restent à créer")
            if meta.get("meme"): warn.append("memecoin")
            add("Fiche du projet","bloque" if cap<30e6 else "prudence" if warn else "ok",t+("" if not warn else ". Attention : "+", ".join(warn))+".")
    spread=(quote["ask"]-quote["bid"])/quote["bid"]
    if not book: add("Liquidité","manque","Carnet d'ordres indisponible.")
    else:
        depth=min(book)
        add("Liquidité","bloque" if spread>.005 or depth<1000 else "prudence" if spread>.003 or depth<5000 else "ok",f"Écart achat-vente {spread*100:.2f} %".replace(".",",")+f", {compact(depth)} disponibles à moins de 1 % du prix.")
    share=E.fee_share(atr,short,max(0,spread))
    add("Frais","bloque" if share>E.FEE_SHARE else "ok",f"Les frais pèsent {share*100:.0f} % de la perte prévue"+(f", le maximum est {E.FEE_SHARE*100:.0f} % : ce marché bouge trop peu." if share>E.FEE_SHARE else "."))
    if opinion: add("Avis de l'analyste IA",opinion["avis"],opinion["raison"])
    tr=(replay or {}).get("short" if short else "trades",[]);avg=sum(tr)/len(tr) if tr else 0
    if lost and now-lost<E.COOLDOWN: add("Passé sur ce marché","bloque","Perte il y a moins de "+str(E.COOLDOWN//86400)+" jours : pause.")
    elif replay is None: add("Passé sur ce marché","manque","Rejeu de la règle pas encore calculé.")
    elif not tr: add("Passé sur ce marché","ok","Aucun cas semblable ces derniers mois.")
    else: add("Passé sur ce marché","ok",f"{len(tr)} cas semblable{'s' if len(tr)>1 else ''} rejoué{'s' if len(tr)>1 else ''} : {avg*100:+.1f} % en moyenne, trop peu pour juger.".replace(".",",",1))
    same=sum(E.is_short(p)==short for p in positions.values());stop=(E.SHORT_STOP if short else E.TREND_STOP)*atr
    lev=E.leverage(lev,stop);add("Risque","bloque" if same>=E.MAX_SAME_SIDE or stop>=.25 else "ok",f"Stop loss à {stop*100:.1f} %".replace(".",",")+f" du prix. Perte maximale prévue {E.RISK_USD*lev*(E.SHORT_RISK if short else 1):.1f} $, gain sans plafond".replace(".0 $"," $").replace(".5 $",",5 $")+(f" (multiplicateur ×{lev:.1f})".replace(".",",").replace(",0)",")") if lev>1 else "")+f". {same} position{'s' if same>1 else ''} déjà dans ce sens.")
    block=[c for c in out if c["status"]=="bloque"];miss=[c for c in out if c["status"]=="manque"];warn=[c for c in out if c["status"]=="prudence"]
    ready=not block and not miss and len(warn)<=E.MAX_WARN
    why="" if ready else (block or miss or [dict(name="Trop de points de prudence",text=str(len(warn))+" sur "+str(E.MAX_WARN)+" admis.")])[0]
    return dict(checks=out,ready=ready,warnings=len(warn),factor=1.0,why=why and why["name"]+" : "+why["text"])
