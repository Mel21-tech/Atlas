"""Run: python server.py [--demo]. A durable paper engine, separate from HTTP."""
import os, argparse, threading, time, sqlite3, json, hmac, hashlib, secrets, gzip, queue, csv, io
from http.cookies import SimpleCookie
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import fast as F
import engine as E
import news as N
import push as P
import dossier as D
import analyst as A
import subprocess,sys
from market import Kraken, Demo, validate, label

BASE=Path(__file__).resolve().parent
PARIS=ZoneInfo("Europe/Paris")
def dumps(v): return json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(",",":"))
class Store:
    def __init__(self,path):
        self.lock=threading.RLock()
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS analyses (symbol TEXT, frame INTEGER, data TEXT NOT NULL, PRIMARY KEY(symbol,frame));
        CREATE TABLE IF NOT EXISTS charts (symbol TEXT, frame INTEGER, data TEXT NOT NULL, PRIMARY KEY(symbol,frame));
        CREATE TABLE IF NOT EXISTS equity (t INTEGER PRIMARY KEY, value REAL NOT NULL, bench REAL);
        CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS news (id TEXT PRIMARY KEY, t REAL NOT NULL, data TEXT NOT NULL);
        """)
        if not self.db.execute("SELECT id FROM state").fetchone(): self.save(E.fresh(),[])
    def get(self,k,default=None):
        with self.lock:
            r=self.db.execute("SELECT data FROM kv WHERE k=?",(k,)).fetchone()
            return json.loads(r[0]) if r else default
    def put(self,k,v):
        with self.lock,self.db: self.db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(k,dumps(v)))
    def add_news(self,items,now):
        with self.lock,self.db:
            self.db.executemany("INSERT OR REPLACE INTO news VALUES(?,?,?)",[(i["id"],i["t"],dumps(i)) for i in items])
            self.db.execute("DELETE FROM news WHERE t<?",(now-N.KEEP,))
    def news(self):
        with self.lock: return [json.loads(r[0]) for r in self.db.execute("SELECT data FROM news ORDER BY t DESC LIMIT 1500")]
    def state(self):
        with self.lock: return json.loads(self.db.execute("SELECT data FROM state WHERE id=1").fetchone()[0])
    def save(self,s,events,analysis=None,chart=None):
        with self.lock,self.db:
            self.db.execute("INSERT OR REPLACE INTO state VALUES(1,?)",(dumps(s),))
            for e in events: self.db.execute("INSERT INTO events(data) VALUES(?)",(dumps(e),))
            if analysis:
                sym,frame,a=analysis
                self.db.execute("INSERT OR REPLACE INTO analyses VALUES(?,?,?)",(sym,frame,dumps(a)))
            if chart:
                sym,frame,b=chart
                self.db.execute("INSERT OR REPLACE INTO charts VALUES(?,?,?)",(sym,frame,dumps(b)))
            if s["heartbeat"]: 
                self.db.execute("INSERT OR REPLACE INTO equity VALUES(?,?,?)",(int(s["heartbeat"]//60)*60,E.equity(s),s.get("bench")))
    def restart(self):
        """Back to the starting capital. The old journal is kept in archive tables."""
        with self.lock,self.db:
            tag=int(time.time());old=self.state()
            for name in ("events","equity"):
                self.db.execute(f"CREATE TABLE {name}_{tag} AS SELECT * FROM {name}");self.db.execute(f"DELETE FROM {name}")
            self.db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)",(f"state_{tag}",dumps(old)))
            s=E.fresh()
            for k in ("catalog","scanned","scan_at","heartbeat","cycle"): s[k]=old.get(k,0)
            self.db.execute("INSERT OR REPLACE INTO state VALUES(1,?)",(dumps(s),))
            self.db.execute("INSERT INTO events(data) VALUES(?)",(dumps(E.event("SYSTÈME","—",time.time(),"Nouveau départ avec 1 000 $ fictifs")),))
    def history(self,limit=100,offset=0,before=None):
        with self.lock:
            rows=self.db.execute("SELECT id,data FROM events WHERE id < ? ORDER BY id DESC LIMIT ? OFFSET ?",(before or 9223372036854775807,limit,offset)).fetchall()
            return [dict(json.loads(r["data"]),id=r["id"]) for r in rows]
    def event(self,id):
        with self.lock:
            r=self.db.execute("SELECT id,data FROM events WHERE id=?",(id,)).fetchone()
            return dict(json.loads(r["data"]),id=r["id"]) if r else None
    def latest(self,symbol,frame):
        with self.lock:
            r=self.db.execute("SELECT data FROM analyses WHERE symbol=? AND frame=?",(symbol,frame)).fetchone()
            return json.loads(r[0]) if r else None
    def chart(self,symbol,frame):
        with self.lock:
            r=self.db.execute("SELECT data FROM charts WHERE symbol=? AND frame=?",(symbol,frame)).fetchone()
            return json.loads(r[0]) if r else []
    def recent_outcomes(self,symbol,frame,kind):
        with self.lock:
            rows=self.db.execute("SELECT data FROM events WHERE json_extract(data,'$.type')='VENTE' AND json_extract(data,'$.symbol')=? AND json_extract(data,'$.analysis.frame')=? AND json_extract(data,'$.analysis.choice')=? ORDER BY id DESC LIMIT 20",(symbol,frame,kind)).fetchall()
            return [json.loads(r[0])["net"] for r in rows]
    def stats(self):
        with self.lock:
            n=self.db.execute("SELECT count(*) FROM events").fetchone()[0]
            rs=self.db.execute("SELECT count(*),coalesce(sum(json_extract(data,'$.net')),0),coalesce(sum(json_extract(data,'$.net')>0),0) FROM events WHERE json_extract(data,'$.type')='VENTE'").fetchone()
            # Whole history, thinned to about 400 points (last value of each slot).
            lo,hi=self.db.execute("SELECT min(t),max(t) FROM equity").fetchone()
            step=max(60,((hi or 0)-(lo or 0))//400)
            curve=self.db.execute("SELECT max(t),value,bench FROM equity GROUP BY t/?",(step,)).fetchall()
            analyzed=self.db.execute("SELECT count(DISTINCT symbol) FROM analyses").fetchone()[0]
            return dict(events=n,closed=rs[0],net=rs[1],wins=rs[2],analyzed=analyzed,
                curve=[list(r) for r in curve])
    def closed(self):
        with self.lock:
            rows=self.db.execute("""SELECT id,json_extract(data,'$.symbol'),json_extract(data,'$.name'),json_extract(data,'$.time'),json_extract(data,'$.net'),
                json_extract(data,'$.budget'),json_extract(data,'$.fee'),json_extract(data,'$.opened'),json_extract(data,'$.reason'),json_extract(data,'$.analysis.choice'),json_extract(data,'$.test'),
                json_extract(data,'$.analysis.frame'),json_extract(data,'$.analysis.features.atr'),json_extract(data,'$.analysis.features.price'),json_extract(data,'$.analysis.bar'),
                json_extract(data,'$.high'),json_extract(data,'$.entry'),json_extract(data,'$.risk'),json_extract(data,'$.side'),json_extract(data,'$.order')
                FROM events WHERE json_extract(data,'$.type')='VENTE' ORDER BY id""").fetchall()
            keys=("id","symbol","name","time","net","budget","fee","opened","reason","strategy","test","frame","atr","ref","bar","high","entry","risk","side","order")
            return [dict(zip(keys,r),mode="Trades éclair" if r[9] in F.SPARKS else "Trades rapides" if r[9] in F.RULES else "Paris à la baisse (4 h)" if r[-2]=="short" else "Suivi de tendance (4 h)" if r[11]==E.TREND_FRAME else "Anciennes règles (abandonnées)") for r in rows]
    def days(self):
        """Result of each Paris day: last value of the day minus last value of the day before."""
        with self.lock:rows=self.db.execute("SELECT max(t),value FROM equity GROUP BY t/900 ORDER BY t").fetchall()
        last={}
        for t,v in rows:last[datetime.fromtimestamp(t,PARIS).strftime("%Y-%m-%d")]=v
        out=[];before=E.START
        for d,v in last.items():out.append([d,round(v-before,2)]);before=v
        return out[-30:]
    def equity_range(self):
        with self.lock: return [r[0] for r in self.db.execute("SELECT value FROM equity ORDER BY t")]

def money(v): return f"{v:,.2f}".replace(","," ").replace(".",",")+" $"
def signed(v): return ("+" if v>=0 else "−")+money(abs(v))
def short_price(v): return (f"{v:.2f}" if v>=1 else f"{v:.6g}").replace(".",",")
WHY={E.SHORT:"la tendance de fond est baissière et le prix vient de casser son plus bas de 10 jours",E.TREND:"la tendance de fond est haussière et le prix vient de dépasser son plus haut de 20 jours","Tendance":"la tendance monte","Cassure":"le prix vient de dépasser un plafond avec beaucoup de volume","Retour à la moyenne":"le prix est anormalement bas par rapport à sa moyenne"}
END={"Take profit":"l'objectif est atteint","Stop loss":"le prix a touché le seuil de protection","Stop suiveur":"le mouvement s'est inversé, donc le stop suiveur a joué",
     "Appel de marge":"la perte avait presque mangé la mise, fermeture forcée","Sortie anticipée":"j'ai repéré un problème","Durée maximale":"la durée maximale est écoulée","Limite globale / arrêt manuel":"tu as demandé l'arrêt, ou la limite de perte globale est atteinte"}
# Every losing trade gets one cause and the rule that now prevents or limits it.
LESSONS={
    "calme":("le marché ne bougeait pas assez pour payer les frais.","Marché trop calme","Atlas exige maintenant un minimum de mouvement et écarte les jetons collés au dollar."),
    "rapide":("le mouvement attendu n'est pas venu.","Signal rapide raté","La perte de chaque trade rapide est fixée d'avance : environ 2 $."),
    "court":("le trade était trop court, les frais pèsent trop lourd.","Trade trop court","Atlas ne trade plus que sur 4 h, pour viser des mouvements bien plus grands que les frais."),
    "tard":("l'achat est arrivé trop longtemps après le signal.","Achat trop tardif","Si le prix a déjà filé depuis le signal, Atlas laisse passer."),
    "rendu":("le trade était gagnant, puis il a tout rendu.","Gain rendu","Le stop remonte avec le prix, mais assez loin pour laisser vivre la tendance."),
    "faux":("faux départ, le prix n'est jamais vraiment parti dans le bon sens.","Faux départ","Pause de quelques jours sur ce marché après une perte."),
    "retour":("la tendance s'est retournée.","Retournement","Pause de quelques jours sur ce marché après une perte.")}
def lesson(net,frame,atr,price,bar,opened,high,entry,risk,order=None,fast=False):
    if net>=0:return None
    if fast:return "rapide"
    if atr and price and atr/price<.003:return "calme"
    if frame and frame<E.TREND_FRAME:return "court"
    waited=order and "Market" not in order  # a waiting order is meant to fill later
    if not waited and opened-bar-frame*60>45*60:return "tard"
    if high and risk:
        if high>=entry+risk:return "rendu"
        if high<entry+.3*risk:return "faux"
    return "retour"
def goal(e): return f"Take profit à {short_price(e['take'])}." if e.get("take") else "Pas de plafond de gain : il garde le trade tant que la tendance tient."
def boost(e):
    v=e.get("lev") or 1;why=e.get("lev_why")
    return (" (multiplicateur ×"+f"{v:.1f}".replace(".0","").replace(".",",")+(" : "+why if why else "")+")") if v>1 or why else ""
def plain(e,name):
    """One simple sentence per trade."""
    if e["type"]=="ORDRE":
        return f"{e['order']} sur {name} à {short_price(e['level'])}"+(f" (prix limite {short_price(e['limit'])})" if e.get("limit") else "")+f" : {e['reason']}. Stop loss {short_price(e['stop'])}"+(f", take profit {short_price(e['take'])}" if e.get("take") else "")+". Dossier complet."
    if e["type"]=="ANNULÉ": return f"{e['order']} sur {name} annulé : {e['reason']}."
    if e["type"]=="ACHAT":
        n=e["analysis"].get("news") or {};extra=""
        if e.get("fast"):
            kind="éclair" if e["analysis"]["choice"] in F.SPARKS else "rapide";verb="Pari "+kind+" à la baisse sur "+name if e.get("side")=="short" else "Achat "+kind+" de "+name
            return f"{verb}, taille {money(e['size'])}, parce que {F.WHY[e['analysis']['choice']]}. Stop loss {short_price(e['stop'])}, objectif {short_price(e['take'])}, fermé au plus tard dans {e['hours']} h."
        if e.get("side")=="short":
            if n.get("known"): extra=" et l'actu est mauvaise" if n["tone"]=="négative" else ", malgré une actu plutôt bonne" if n["factor"]<1 else ""
            return f"Je parie {money(e['budget'])}{boost(e)} sur la baisse de {name} parce que {WHY[E.SHORT]}{extra}. Type d'ordre : {e.get('order')}. Stop loss à {short_price(e['stop'])}, il descend tout seul quand le prix baisse. "+goal(e)
        if n.get("known"): extra=" et l'actu est bonne" if n["tone"]=="positive" else ", malgré une actu mitigée" if n["factor"]<1 else " et rien d'inquiétant dans l'actu"
        return f"J'ai acheté {name} pour {money(e['budget'])}{boost(e)} parce que {WHY.get(e['analysis']['choice'],'un signal est validé')}{extra}. "+f"Type d'ordre : {e.get('order') or 'Buy by Market'}. Stop loss à {short_price(e['stop'])}, il remonte tout seul quand le prix monte. "+goal(e)
    if e["type"]=="VENTE": return (f"J'ai fermé mon pari à la baisse sur {name}" if e.get("side")=="short" else f"J'ai vendu {name}")+f" parce que {END.get(e['reason'],e['reason'])}{' : '+e['note'] if e.get('note') else ''}. Résultat : {signed(e['net'])}."+(" Leçon : "+LESSONS[e["lesson"]][0] if e.get("lesson") else "")
    return e["reason"]
def summarize(closed,values,start):
    """Figures of the statistics page."""
    wins=[c["net"] for c in closed if c["net"]>0];losses=[c["net"] for c in closed if c["net"]<=0]
    def group(key):
        out={}
        for c in closed:
            g=out.setdefault(c[key] or "—",dict(name=c[key] or "—",count=0,wins=0,net=0.0));g["count"]+=1;g["wins"]+=c["net"]>0;g["net"]+=c["net"]
        return sorted(out.values(),key=lambda g:g["net"],reverse=True)
    lessons={}
    for c in closed:
        k=lesson(c["net"],c["frame"],c["atr"],c["ref"],c["bar"],c["opened"],c["high"],c["entry"],c["risk"],c["order"],c["strategy"] in F.RULES)
        if k:
            g=lessons.setdefault(k,dict(name=LESSONS[k][1],rule=LESSONS[k][2],count=0,net=0.0));g["count"]+=1;g["net"]+=c["net"]
    lessons=sorted(lessons.values(),key=lambda g:g["net"])
    peak,draw=start,0.0
    for v in values: peak=max(peak,v);draw=max(draw,1-v/peak)
    n=len(closed);pick=lambda c:dict(id=c["id"],name=c["name"] or c["symbol"],net=c["net"],time=c["time"])
    return dict(count=n,wins=len(wins),win_rate=len(wins)/n if n else None,net=sum(c["net"] for c in closed),
        average_win=sum(wins)/len(wins) if wins else None,average_loss=sum(losses)/len(losses) if losses else None,
        profit_factor=sum(wins)/-sum(losses) if losses and sum(losses)<0 else None,duration=sum(c["time"]-c["opened"] for c in closed)/n if n else None,
        best=pick(max(closed,key=lambda c:c["net"])) if n else None,worst=pick(min(closed,key=lambda c:c["net"])) if n else None,
        drawdown=draw,markets=group("name"),strategies=group("strategy"),reasons=group("reason"),modes=group("mode"),orders=group("order"),lessons=lessons)

NEWS_EVERY=600
DOWN_AFTER=600
class Service:
    def __init__(self,store,feed,demo,interval=30):
        self.store=store; self.feed=feed; self.demo=demo; self.interval=interval
        self.cat={};self.quotes={};self.cat_at=0;self.queue=[];self.scan_index=0;self.priority_index=0;self.urgent=None;self.running=True
        self.lock=threading.RLock();self.started=time.time()
        self.fail_since=None;self.alerted=False;self.scan_alerted=False;self.scan_beat=time.time();self.last_beat=store.state()["heartbeat"]
        self.items=store.news();self.world=N.climate(self.items,store.get("tension",[]),time.time());self.news_at=0;self.news_errors={}
        self.prefs=dict(dict(favorites=[],blacklist=[],memes=False,guard=True,shorts=True,leverage=1,mode="prudent",fast=True,spark=False),**store.get("prefs",{}));E.set_mode(self.prefs["mode"])
        self.analyst=A.Analyst(store,"" if demo else None);self.past=None;self.past_step="";self.data=None
        self.sources=D.Sources(store);self.seen={};self.health={};self.replays=store.get("replays55",{});self.regime={};self.regime_at=0;self.outbox=queue.Queue(maxsize=200);self.stats_cache=(0,None)
        self.vapid=store.get("vapid")
        self.perps=set(store.get("perps",[]));self.perps_at=0;self.fast_seen={};self.fast_btc=(0,None)
        if not self.vapid: self.vapid=P.new_key();store.put("vapid",self.vapid)
    # --- notifications -------------------------------------------------
    def notify(self,title,body,tag,url="/"):
        try:self.outbox.put_nowait(dict(title=title,body=body,tag=tag,url=url))
        except queue.Full:pass
    def push_loop(self):
        while self.running:
            try:msg=self.outbox.get(timeout=2)
            except queue.Empty:continue
            try:self.deliver(msg)
            except Exception as e:print("Notification : "+str(e)[:160],flush=True)
    def deliver(self,msg):
        gone=[];errors=[]
        subs=self.store.get("subs",[])
        for sub in subs:
            r=P.send(sub,msg,self.vapid)
            if r=="gone":gone.append(sub["endpoint"])
            elif r!="ok":errors.append(r)
        if gone:
            with self.lock:self.store.put("subs",[x for x in self.store.get("subs",[]) if x["endpoint"] not in gone])
        if errors:print("Notification refusée : "+"; ".join(errors)[:300],flush=True)
        return dict(sent=len(subs)-len(gone)-len(errors),errors=errors)
    def subscribe(self,sub):
        sub=P.check(sub)
        with self.lock:
            subs=[x for x in self.store.get("subs",[]) if x["endpoint"]!=sub["endpoint"]]
            self.store.put("subs",(subs+[sub])[-10:])
    def unsubscribe(self,endpoint):
        with self.lock:self.store.put("subs",[x for x in self.store.get("subs",[]) if x["endpoint"]!=endpoint])
    def finish(self,e):
        """Complete an event with a readable name and sentence, then notify."""
        base=self.cat.get(e["symbol"],{}).get("base",e["symbol"]);e["name"]=label(base)
        if e["type"]=="VENTE":
            a=e["analysis"];e["lesson"]=lesson(e["net"],a["frame"],a["features"]["atr"],a["features"]["price"],a["bar"],e["opened"],e["high"],e["entry"],e["risk"],e.get("order"),e.get("fast"))
        e["test"]=bool((e.get("analysis") or {}).get("test"));e["plain"]=("Trade test. " if e["test"] else "")+plain(e,e["name"])
        if e["type"]=="ACHAT":self.notify("Atlas parie à la baisse sur "+e["name"] if e.get("side")=="short" else ("Test : Atlas" if e["test"] else "Atlas")+" a pris position sur "+e["name"],e["plain"],e["trade_id"]+"-in")
        elif e["type"]=="VENTE":self.notify(("Gain " if e["net"]>=0 else "Perte ")+signed(e["net"])+" sur "+e["name"],e["plain"],e["trade_id"]+"-out")
        return e
    def daily(self,s,now):
        """Evening summary, once a day from 20:00 Paris time."""
        local=datetime.fromtimestamp(now,PARIS);day=local.date().isoformat()
        if local.hour<20 or self.store.get("summary")==day:return
        self.store.put("summary",day)
        midnight=local.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
        done=[c for c in self.store.closed() if c["time"]>=midnight];total=E.equity(s)
        trades=f"{len(done)} vente{'s' if len(done)>1 else ''} ({signed(sum(c['net'] for c in done))})" if done else "aucune vente"
        bench=f" Bitcoin seul : {money(s['bench'])}." if s.get("bench") else ""
        self.notify("Bilan du soir : "+signed(total-s["day_start"]),f"Portefeuille fictif {money(total)}, {trades}, {len(s['positions'])} position(s) ouverte(s).{bench}","bilan-"+day)
    def benchmark(self,s,q):
        """What the same starting capital would be worth, held in Bitcoin since day one."""
        sym=next((k for k,m in self.cat.items() if m["base"]==("DEMO-A" if self.demo else "BTC")),None)
        if not sym or sym not in q:return
        if not s.get("bench_qty"):s["bench_qty"]=E.START/(E.fee_price(q[sym]["ask"],"buy")*(1+E.FEE))
        s["bench"]=s["bench_qty"]*q[sym]["bid"]
    # --- news ----------------------------------------------------------
    def news_cycle(self):
        now=time.time();fresh=[];errors={}
        for key,name,url,kind in N.FEEDS:
            try:fresh+=N.parse(N.download(url),name,kind,now)
            except Exception as e:errors[name]=str(e)[:100]
        known={i["id"]:i for i in self.items}
        fresh=[N.apply(i,known[i["id"]]["ai"]) if "ai" in known.get(i["id"],{}) else i for i in fresh]
        self.store.add_news(fresh,now);items=self.store.news()
        read=self.analyst.read(items,now)
        if read:
            self.store.add_news([N.apply(i,read[i["id"]]) for i in items if i["id"] in read],now);items=self.store.news()
        # The analyst and the word list do not score tension alike: relearn the usual level.
        mode="ia" if any("ai" in i for i in items) else "mots"
        if self.store.get("tension_mode","mots")!=mode:self.store.put("tension_mode",mode);self.store.put("tension",[])
        past=self.store.get("tension",[]);world=N.climate(items,past,now)
        if world["level"]!="Inconnu" and (not past or now-past[-1][0]>=3600):
            past=[p for p in past if now-p[0]<=14*N.DAY]+[[now,world["tension"]]];self.store.put("tension",past)
        with self.lock:
            if self.world["level"]!="Extrême" and world["level"]=="Extrême":
                self.notify("Tension mondiale extrême","Atlas suspend les nouveaux achats, sauf l'or. Les protections restent actives.","tension")
            self.items=items;self.world=world;self.news_errors=errors
            if len(errors)<len(N.FEEDS):self.news_at=now
    def news_loop(self):
        while self.running:
            try:self.news_cycle()
            except Exception as e:print("Actualités : "+str(e)[:160],flush=True)
            time.sleep(NEWS_EVERY)
    def verdict(self,sym,now):
        m=self.cat[sym]
        # Old headlines are no information: after 6 h without any feed they are ignored.
        if now-self.news_at>6*3600:return N.assess([],N.climate([],[],now),m["base"],m["category"],now)
        return N.assess(self.items,self.world,m["base"],m["category"],now)
    # --- preferences ----------------------------------------------------
    def banned(self,sym):
        return sym in self.prefs["blacklist"] or self.cat.get(sym,{}).get("pegged",False) or (self.prefs["memes"] and self.cat.get(sym,{}).get("meme",False))
    def set_pref(self,body):
        with self.lock:
            p=json.loads(json.dumps(self.prefs))
            for k in ("memes","guard","shorts","fast","spark"):
                if k in body:p[k]=body[k] is True
            if "mode" in body:
                if body["mode"] not in E.MODES:raise ValueError("Mode invalide")
                p["mode"]=body["mode"];E.set_mode(p["mode"])
            if "leverage" in body:
                if body["leverage"]!="auto" and (isinstance(body["leverage"],bool) or body["leverage"] not in E.LEVERAGES):raise ValueError("Multiplicateur invalide")
                p["leverage"]=body["leverage"]
            if "symbol" in body:
                sym=body["symbol"];lst=body.get("list")
                if sym not in self.cat or lst not in ("favorites","blacklist","none"):raise ValueError("Préférence invalide")
                for k in ("favorites","blacklist"):p[k]=[x for x in p[k] if x!=sym]
                if lst!="none":p[lst].append(sym)
            self.prefs=p;self.store.put("prefs",p)
    def quote_cycle(self):
        now=time.time()
        if not self.cat or now-self.cat_at>3600:
            cat=self.feed.catalog()
            if not cat: raise RuntimeError("Catalogue vide")
            if now-self.perps_at>12*3600:
                try:
                    p=self.feed.perps();self.perps_at=now;self.perps=p;self.store.put("perps",sorted(p))
                except Exception as e:print("Contrats Kraken : "+str(e)[:120],flush=True)
            for m in cat.values():
                if self.perps:m["shortable"]=m["base"] in self.perps
            with self.lock: self.cat=cat;self.cat_at=now
        q=self.feed.quotes(self.cat)
        if not q: raise RuntimeError("Aucune cotation disponible")
        now=time.time()
        with self.lock:
            self.quotes=q
            s=self.store.state(); s["lev"]=self.prefs["leverage"];s["heartbeat"]=now;s["last_error"]="";s["catalog"]=len(self.cat);s["cycle"]+=1
            before=s["status"]
            es=[self.finish(e) for e in E.manage(s,q,now,datetime.fromtimestamp(now,PARIS).date().isoformat(),self.surveil(s,q,now))]
            es+=[self.finish(e) for e in E.work_orders(s,q,now,lambda k:(self.cat[k]["minimum"],self.cat[k]["decimals"],self.cat[k]["costmin"]),self.recheck)]
            self.benchmark(s,q)
            self.store.save(s,es)
            if s["status"]=="locked" and before!="locked":self.notify("Atlas s'est verrouillé",(("Limite du jour atteinte. Il reprend demain." if s.get("lock")=="jour" else "Limite totale atteinte. Il ne trade plus : relance-le dans Réglages, Nouveau départ.")+" (Limites : {:.0f} % par jour, {:.0f} % au total.)").format(*(100*x for x in E.limits(s["lev"]))),"verrou")
            gap=now-self.last_beat if self.last_beat else 0
            if self.alerted:self.notify("Atlas est reparti","Les cours arrivent de nouveau.","panne")
            elif gap>DOWN_AFTER:self.notify("Atlas a été coupé",f"Il ne tournait plus depuis {round(gap/60)} min. Il vient de repartir.","panne")
            self.last_beat=now;self.fail_since=None;self.alerted=False
            stuck=now-max(self.scan_beat,self.started)>1800  # an idle engine is not a stuck one
            if stuck and not self.scan_alerted:self.notify("Atlas n'analyse plus","Aucune analyse depuis 30 min. Regarde les logs sur Railway.","analyse")
            self.scan_alerted=bool(stuck)
            self.daily(s,now)
    def market_up(self,t):
        """Is Bitcoin above its 100-day average? None when unknown."""
        return True if self.demo else self.regime.get(int(t//86400)*86400)
    def refresh_regime(self):
        now=time.time()
        if self.demo or now-self.regime_at<(6*3600 if self.market_up(now) is not None else 300):return
        self.regime_at=now
        sym=next((k for k,m in self.cat.items() if m["base"]=="BTC"),None)
        if sym:self.regime=E.regime(self.feed.bars(sym,1440))
    def trend_markets(self):
        """Markets that may be bought: the most traded ones."""
        ok=[k for k in self.cat if k in self.quotes and not self.banned(k)]
        ok.sort(key=lambda k:self.quotes[k]["volume"],reverse=True)
        fav=[k for k in self.prefs["favorites"] if k in ok]
        return list(dict.fromkeys(fav+ok[:E.TREND_MARKETS]))
    def pick(self):
        """As soon as a 4 h candle closes, the tradable markets go first (about 3 min
        for all of them). The remaining time covers the rest of the catalogue."""
        self.scan_index+=1
        if self.urgent and self.scan_index%5==0:
            out=self.urgent;self.urgent=None;return out
        now=time.time();size=E.TREND_FRAME*60;slot=int(now//size)*size-size
        if now-slot-size>=20:  # let Kraken commit the candle
            for sym in dict.fromkeys([k for k in self.store.state()["positions"] if k in self.cat]+self.trend_markets()):
                bar,tried=self.seen.get(sym,(0,0))
                if bar<slot and now-tried>=300:
                    self.seen[sym]=(bar,now);return sym,E.TREND_FRAME
        if not self.queue:
            symbols=sorted((x for x in self.cat if x in self.quotes and not self.banned(x)),key=lambda x:self.quotes[x]["volume"],reverse=True)
            self.queue=[(x,E.TREND_FRAME) for x in symbols if self.seen.get(x,(0,0))[0]<slot]
        return self.queue.pop(0) if self.queue else None
    def fast_markets(self):
        ok=[k for k,m in self.cat.items() if k in self.quotes and m["category"] in ("Crypto","Démo") and m["shortable"] and not self.banned(k)]
        return sorted(ok,key=lambda k:-self.quotes[k]["volume"])[:F.MARKETS]
    def pick_fast(self):
        """Every hour, Bitcoin first, then the 30 most traded markets."""
        if not self.prefs["fast"]:return None
        now=time.time();slot=int(now//3600)*3600-3600;btc=next((k for k,m in self.cat.items() if m["base"]==("DEMO-A" if self.demo else "BTC")),None)
        if now-slot-3600<15 or not btc:return None
        for sym in [btc]+self.fast_markets():
            bar,tried=self.fast_seen.get(sym,(0,0))
            if bar<slot and now-tried>=120:
                self.fast_seen[sym]=(bar,now);return sym
            if sym==btc and bar<slot:return None
    def scan_fast(self,sym):
        rows=self.feed.bars(sym,60);now=time.time();bar=rows[-1][0]
        if bar+3600>now or now-bar>2*3600:raise ValueError("Bougie de 1 h périmée")
        slow=self.store.chart(sym,E.TREND_FRAME)
        if not slow or now-slow[-1][0]>12*3600:slow=self.feed.bars(sym,E.TREND_FRAME)
        f=F.series(rows[-420:],sum(r[4] for r in slow[-300:])/300)[-1] if len(slow)>=300 and len(rows)>=200 else None
        with self.lock:
            self.fast_seen[sym]=(bar,now)
            if self.cat[sym]["base"]==("DEMO-A" if self.demo else "BTC"):self.fast_btc=(bar,f)
            s=self.store.state();s["lev"]=self.prefs["leverage"];s["scan_at"]=now;s["scanned"]+=1;s["scan_error"]="";s["fast_at"]=now
            b=self.fast_btc[1] if self.fast_btc[0]==bar else None;events=[];a=None;name=None
            if f and b:
                f=F.join(f,b);name=F.rule(f)
                if name in F.SPARKS and not self.prefs["spark"] or name and F.RULES[name][0]<0 and not self.prefs["shorts"]:name=None
            if name and sym in self.fast_markets():
                a=F.analysis(name,dict(E.features(rows,len(rows)-1),**f),bar,now,rows[-120:]);n=self.verdict(sym,now);a["news"]=n;q=self.quotes.get(sym);up=F.RULES[name][0]>0
                if up and not self.demo and (n["own_block"] or n["level"]=="Extrême"):a["decision"]="REFUS · actualité trop mauvaise pour acheter"
                elif not q or now-q["at"]>45:a["decision"]="REFUS · flux incomplet ou périmé"
                else:
                    m=self.cat[sym];e,why=F.enter(s,sym,q,a,now,m["minimum"],m["decimals"],m["costmin"])
                    if e:
                        a["decision"]="ORDRE EXÉCUTÉ · "+e["order"];events.append(self.finish(e))
                        if s.get("orders",{}).get(sym):E.drop(s,sym,"",now)
                    else:a["decision"]="REFUS · "+why
            self.store.save(s,events,(sym,60,a) if a else None,(sym,60,rows))
    def surveil(self,s,q,now):
        """Every price cycle, re-examine each open position. Returns {market: reason to leave}."""
        out={}
        for sym,p in s["positions"].items():
            short=E.is_short(p);checks=[];leave=None;meta=self.cat.get(sym,{});h=self.health.get(sym,{})
            def add(name,status,text):
                nonlocal leave
                checks.append(dict(name=name,status=status,text=text))
                if status=="bloque" and not leave:leave=text[:1].lower()+text[1:].rstrip(".")
            if p["analysis"]["frame"]==E.TREND_FRAME:
                up=self.market_up(now)
                if up is None:add("Marché global","prudence","Tendance du Bitcoin inconnue pour l'instant.")
                elif short and up and not self.demo:add("Marché global","bloque","Le Bitcoin est repassé au-dessus de sa moyenne sur 100 jours.")
                elif not short and not up and self.prefs["guard"]:add("Marché global","bloque","Le Bitcoin est repassé sous sa moyenne sur 100 jours.")
                elif not short and not up:add("Marché global","prudence","Achat à contre-courant : le Bitcoin est sous sa moyenne sur 100 jours.")
                else:add("Marché global","ok","Toujours dans le bon sens.")
                if h.get("shock",0)>p["opened"]:add("Graphique","bloque","Une grosse bougie est partie à contre-sens.")
                else:add("Graphique","ok","Pas de mouvement violent à contre-sens.")
            if not self.demo and meta:
                n=self.verdict(sym,now)
                if not n["known"]:add("Actualité","prudence","Actualités indisponibles.")
                elif not short and n["own_block"]:add("Actualité","bloque","Nouvelle très négative sur cet actif : « "+(n["titles"][0].get("resume") or n["titles"][0]["title"])[:160].rstrip(".")+" ».")
                elif short and n["score"]>=2.5 and len(n["titles"])>=2:add("Actualité","bloque","Nouvelles très positives sur cet actif : « "+(n["titles"][0].get("resume") or n["titles"][0]["title"])[:160].rstrip(".")+" ».")
                else:add("Actualité","ok","Rien de grave sur cet actif, ton "+n["tone"]+".")
                if n["known"]:
                    if n["level"]=="Extrême" and not short and meta["category"]!="Or":add("Géopolitique","bloque","Tension mondiale extrême.")
                    else:add("Géopolitique","ok" if n["level"]=="Normal" else "prudence","Tension mondiale "+{"Extrême":"extrême","Tendu":"élevée","Normal":"habituelle","Inconnu":"inconnue"}[n["level"]]+".")
            if h.get("thin",0)>=2:add("Liquidité","bloque","Presque plus personne n'achète ni ne vend sur ce marché.")
            elif "depth" in h:add("Liquidité","prudence" if h["thin"] else "ok",D.compact(h["depth"])+" disponibles à moins de 1 % du prix.")
            if sym in q:
                left=(p["stop"]-q[sym]["ask"] if short else q[sym]["bid"]-p["stop"])/q[sym]["last"]
                if left<p["risk"]/p["entry"]*.25:add("Stop loss","prudence",f"Le stop loss est tout près, à {max(0,left)*100:.1f} % du prix.".replace(".",",",1))
            if sym not in q:add("Cours","prudence","Pas de cours frais pour ce marché.")
            p["watch"]=dict(at=now,checks=checks,state="sortie" if leave else "attention" if any(c["status"]=="prudence" for c in checks) else "ok")
            if leave:out[sym]=leave
        return out
    def watch_books(self):
        """One order book at a time: each open position is refreshed about every 10 min."""
        now=time.time()
        with self.lock:
            held=list(self.store.state()["positions"]);self.health={k:v for k,v in self.health.items() if k in held}
            sym=next((k for k in held if now-self.health.get(k,{}).get("at",0)>600),None)
            if not sym:return
            h=self.health.setdefault(sym,{});h["at"]=now
        depth=min(self.feed.depth(sym))
        with self.lock:h["depth"]=depth;h["thin"]=h.get("thin",0)+1 if depth<500 else 0
    def basic_veto(self,sym,side):
        """Cheap reasons not to open a file at all."""
        if sym not in self.trend_markets():return "marché trop peu échangé"
        if side==E.SHORT and not self.prefs["shorts"]:return "paris à la baisse désactivés"
        if side==E.SHORT and not self.cat[sym]["shortable"]:return "Kraken ne permet pas de parier à la baisse sur ce marché"
        if not self.demo and self.perps and self.cat[sym]["category"]=="Crypto" and not self.cat[sym]["shortable"]:return "pas de contrat à terme sur Kraken"
    def brief(self,sym,side,a,now):
        """Everything known about one trade, in plain text, for the analyst."""
        m=self.cat[sym];f=a["features"];n=self.verdict(sym,now);p=self.sources.project(m["base"],f["price"]);w=self.world
        lines=[f"Date : {datetime.fromtimestamp(now,PARIS):%d/%m/%Y %H:%M} (Paris)",f"Actif : {m['label']} ({m['base']}), {m['category']}","Sens : "+("pari à la baisse" if side==E.SHORT else "achat")+", tenu de quelques heures à quelques jours",
            f"Prix : {f['price']:.6g}, moyenne 50 jours {f.get('sma50d',0):.6g}, RSI {f['rsi']:.0f}, volume {f['volume_ratio']:.1f} fois la normale, mouvement moyen {f['atr']/f['price']*100:.1f} % par bougie de 4 h",
            "Bitcoin au-dessus de sa moyenne sur 100 jours : "+{True:"oui",False:"non",None:"inconnu"}[self.market_up(now)],f"Peur et avidité : {self.sources.fear.get('value','inconnu')} sur 100",f"Tension mondiale : {w['level']}"]
        if isinstance(p,dict):
            d=p.get("detail") or {};lines.append(f"Projet : {p['name']}, capitalisation {D.compact(p['market_cap'])}, catégories {', '.join(d.get('categories') or []) or 'inconnues'}. {d.get('text','')}")
        lines.append("Articles sur cet actif, 24 h :");lines+=["- "+t["title"]+(" ("+t["resume"]+")" if t.get("resume") else "") for t in n["titles"]] or ["- aucun"]
        big=sorted((i for i in self.items if now-i["t"]<=86400 and "ai" in i),key=lambda i:max(abs(i["ai"]["crypto"]),i["ai"]["tension"]),reverse=True)[:12]
        return "\n".join(lines+["Actualités les plus marquantes, 24 h :"]+["- "+i["ai"]["resume"] for i in big])
    def decide(self,s,sym,q,a,n,book,now,events,opinion=None):
        """Complete the file, then choose an order type. No complete file, no order."""
        side=a["choice"] or a["setup"];short=side==E.SHORT;meta=self.cat[sym]
        lost=max((c["time"] for c in self.store.closed() if c["symbol"]==sym and c["net"]<0 and c["frame"]==E.TREND_FRAME),default=0)
        a["market_up"]=(not short) if self.demo and self.market_up(now) else self.market_up(now);a["penalty"]=bool(opinion and opinion["avis"]=="prudence")
        lev=self.prefs["leverage"];lev=E.choose_leverage(s,a,short)[0] if lev=="auto" else lev
        d=D.build("short" if short else "long",sym,meta,a,q,book,self.sources,n,(not short) if self.demo and self.market_up(now) else self.market_up(now),self.prefs["guard"],self.replays.get(sym),lost,E.slow(s),now,self.demo,opinion,lev)
        a["dossier"]=d
        if now-a["bar"]-a["frame"]*60>E.MAX_DELAY:a["decision"]="REFUS · Trop tard : une nouvelle bougie est close";return
        if not d["ready"]:a["decision"]="PAS D'ORDRE · "+d["why"];return
        plan=E.choose_order(a,q)
        if plan["kind"] in ("stop","stoplimit") and d["warnings"]>E.STOP_WARN:a["decision"]="J'ATTENDS · le niveau n'est pas encore cassé et le dossier a "+str(d["warnings"])+" points de prudence";return
        if plan["kind"]=="market":
            e,why=E.enter(s,sym,q,a,now,meta["minimum"],meta["decimals"],meta["costmin"],d["factor"]);done="ORDRE EXÉCUTÉ · "+E.order_name("market",short)
            if e and s["orders"].get(sym):E.drop(s,sym,"",now)
        else:e,why=E.place(s,sym,a,plan,d["factor"],now);done="ORDRE PLACÉ · "+E.order_name(plan["kind"],short)
        if e:events.append(self.finish(e));a["decision"]=done
        else:a["decision"]="REFUS · "+str(why)
    def recheck(self,sym,o):
        """Last look when a waiting order is about to execute: has the situation changed?"""
        now=time.time();short=o["short"];up=self.market_up(now)
        if self.banned(sym):return "marché mis en liste noire"
        if short and not self.prefs["shorts"]:return "paris à la baisse désactivés"
        if not self.demo and (up is not False if short else self.prefs["guard"] and not up):return "la tendance du marché global a changé"
        n=self.verdict(sym,now)
        if not self.demo and (not n["known"] or n["level"]=="Extrême" and (short or self.cat[sym]["category"]!="Or") or not short and n["own_block"]):return "l'actualité a changé"
        if sum(E.is_short(p)==short for p in E.slow(self.store.state()).values())>=E.MAX_SAME_SIDE:return "déjà assez de positions dans ce sens"
    def cancel_order(self,sym):
        with self.lock:
            s=self.store.state();e=E.drop(s,sym,"annulé à la main",time.time())
            if not e:raise ValueError("Aucun ordre en attente sur ce marché")
            self.store.save(s,[self.finish(e)])
    def sources_loop(self):
        while self.running:
            try:self.sources.refresh()
            except Exception as e:print("Sources : "+str(e)[:160],flush=True)
            time.sleep(60)
    def scan(self):
        try:self.refresh_regime()
        except Exception as e:print("Marché global : "+str(e)[:160],flush=True)
        try:self.watch_books()
        except Exception as e:print("Surveillance : "+str(e)[:160],flush=True)
        with self.lock:quick=self.pick_fast()
        if quick:return self.scan_fast(quick)
        with self.lock: job=self.pick()
        if not job:return
        sym,frame=job
        if sym not in self.cat:return
        try:rows=self.feed.bars(sym,frame)
        except ValueError as e:
            if "Historique insuffisant" not in str(e):raise
            size=frame*60;self.seen[sym]=(int(time.time()//size)*size-size,time.time());return  # too young: next candle
        now=time.time()
        if rows[-1][0]+frame*60>now or now-rows[-1][0]>frame*120: raise ValueError("Dernière bougie périmée ou ouverte")
        # Save any fully closed market chart; calculate model independently.
        a=E.analyze(rows,frame,now)
        if a is None:return
        if frame==E.TREND_FRAME and len(rows)>=300 and now-self.replays.get(sym,{}).get("at",0)>20*3600 and sym in self.trend_markets() and self.market_up(now) is not None:
            r=dict(trades=E.replay(rows,"long",self.market_up),all=E.replay(rows),short=E.replay(rows,"short",lambda t:self.market_up(t) is False) if self.cat[sym]["shortable"] else [],hold=rows[-1][4]/rows[-420][4]-1 if len(rows)>420 else 0.0);self.replays[sym]=dict(r,at=now,days=(len(rows)-300)/6);self.store.put("replays55",self.replays)
        # Network research happens before taking the lock.
        book=None;veto=None;opinion=None;side=a["choice"] or a.get("setup")
        if frame==E.TREND_FRAME and side:
            with self.lock:veto=self.basic_veto(sym,side)
            if not veto:
                try:book=self.feed.depth(sym)
                except Exception as e:print("Carnet : "+str(e)[:120],flush=True)
                if not self.demo:self.sources.project(self.cat[sym]["base"],a["features"]["price"])
                if self.analyst.on:
                    with self.lock:facts=self.brief(sym,side,a,now)
                    opinion=self.analyst.opinion((sym,side,a["bar"]),facts) or dict(avis="prudence",raison="Analyste IA injoignable. "+self.analyst.error)
                now=time.time()
        with self.lock:
            s=self.store.state();s["lev"]=self.prefs["leverage"];s.setdefault("orders",{});s["scan_at"]=now;s["scanned"]+=1;s["scan_error"]=""
            # Reuse only fresh, complete quotes and refuse if any open position is unpriced.
            events=[]; q=self.quotes.get(sym)
            # Guard based on actual paper outcomes. This veto does not alter historical scores.
            if frame==E.TREND_FRAME:
                self.seen[sym]=(a["bar"],now);p=s["positions"].get(sym)
                if p and p["analysis"]["frame"]==E.TREND_FRAME and a["bar"]+frame*60>p["opened"]:E.trail(p,rows)
                if p and a["bar"]+frame*60>p["opened"] and E.shock(rows[-1],p["analysis"]["features"]["atr"],E.is_short(p)):self.health.setdefault(sym,{})["shock"]=a["bar"]+frame*60
            if a["choice"]:
                outcomes=self.store.recent_outcomes(sym,frame,a["choice"])
                a["paper_feedback"]={"count":len(outcomes),"net":sum(outcomes)}
                if len(outcomes)>=8 and sum(outcomes)<0:
                    a["explanation"]="Stratégie suspendue : bilan des dernières opérations fictives négatif."
                    a["choice"]=None
            n=self.verdict(sym,now);a["news"]=n;side=a["choice"] or a.get("setup")
            fresh=q and now-q["at"]<=45 and all(k in self.quotes and now-self.quotes[k]["at"]<=45 for k in s["positions"])
            if frame!=E.TREND_FRAME:a["decision"]="REFUS · observation seulement, les frais sont trop lourds sur cet intervalle"
            elif self.banned(sym):a["decision"]="REFUS · marché sur ta liste noire"
            elif not side:a["decision"]="Pas d'occasion"
            elif veto:a["decision"]="REFUS · "+veto
            elif not fresh:a["decision"]="REFUS · flux incomplet ou périmé"
            else:self.decide(s,sym,q,a,n,book,now,events,opinion)
            self.store.save(s,events,(sym,frame,a),(sym,frame,rows))
    def quote_loop(self):
        while self.running:
            t=time.monotonic()
            try:self.quote_cycle()
            except Exception as e:
                with self.lock:
                    self.quotes={};s=self.store.state();s["last_error"]="Flux indisponible : "+str(e)[:160];self.store.save(s,[])
                    now=time.time();self.fail_since=self.fail_since or now
                    if now-self.fail_since>DOWN_AFTER and not self.alerted:
                        self.alerted=True;self.notify("Atlas ne reçoit plus les cours","Le moteur est bloqué depuis 10 min : "+str(e)[:120],"panne")
            time.sleep(max(1,self.interval-(time.monotonic()-t)))
    def scan_loop(self):
        while self.running:
            t=time.monotonic()
            with self.lock:available=bool(self.quotes)
            if available:
                try:
                    self.scan();self.scan_beat=time.time()
                except Exception as e:
                    with self.lock:
                        s=self.store.state();s["scan_error"]="Analyse non terminée : "+str(e)[:160];self.store.save(s,[])
                    time.sleep(3)
            time.sleep(max(.1,2.5-(time.monotonic()-t)))
    def snapshot(self,lite=False):
        with self.lock:
            now=time.time();s=self.store.state()
            if now-self.stats_cache[0]>20 or self.stats_cache[1] is None:self.stats_cache=(now,self.store.stats())
            stats=self.stats_cache[1]
            markets=[]
            for key,meta in ({} if lite else self.cat).items():
                q=self.quotes.get(key)
                markets.append(dict(meta,**(q or {}),position=key in s["positions"],favorite=key in self.prefs["favorites"],banned=self.banned(key),listed=key in self.prefs["blacklist"]))
            markets.sort(key=lambda m:(not m["position"],-m.get("volume",0),m["name"]))
            positions=[]
            for k,p in s["positions"].items():
                q=self.quotes.get(k)
                positions.append(dict({x:v for x,v in p.items() if x!="analysis"},style=p["analysis"].get("style"),symbol=k,label=label(self.cat.get(k,{}).get("base",k)),name=self.cat.get(k,{}).get("name",k),mark=s["marks"].get(k,p["entry"]),
                    fresh=bool(q and now-q["at"]<90),net=E.settle(p,s["marks"].get(k,p["entry"]))[2]-p["budget"]))
            slot=int(now//3600)*3600-3600;hour=dict(looked=sum(b>=slot for b,_ in self.fast_seen.values()),taken=sum(bool(p.get("fast")) and p["opened"]>=slot+3600 for p in s["positions"].values()))
            if not hour["looked"]:hour=dict(looked=0,taken=0)
            return dict(version="8.1",catalog=len(self.cat),hour=hour,fast=self.prefs["fast"],spark=self.prefs["spark"],fast_at=s.get("fast_at",0),fast_open=len(F.held(s)),fee=E.FEE,start=E.START,bench=s.get("bench"),bench_name="DEMO-A" if self.demo else "Bitcoin",max_positions=E.MAX_POS,max_exposure=E.MAX_EXPOSURE,position_cap=E.TREND_CAP,risk_usd=E.RISK_USD,gain_usd=E.GAIN_USD,memes=self.prefs["memes"],guard=self.prefs["guard"],mode=self.prefs["mode"],lock=s.get("lock"),leverage=self.prefs["leverage"],leverages=E.LEVERAGES,limits=E.limits(self.prefs["leverage"]),shorts=self.prefs["shorts"],market_up=self.market_up(now),
                        news=dict(self.world,at=self.news_at,errors=self.news_errors),devices=len(self.store.get("subs",[])),demo=self.demo,at=now,heartbeat=s["heartbeat"],last_error=s["last_error"],status=s["status"],cash=s["cash"],
                        total=E.equity(s),fees=s["fees"],peak=s["peak"],positions=positions,markets=None if lite else markets,stats=stats,
                        orders=[dict({k:v for k,v in o.items() if k!="analysis"},symbol=k2,label=label(self.cat.get(k2,{}).get("base",k2)),mark=self.quotes.get(k2,{}).get("last")) for k2,o in s.get("orders",{}).items()],fear=self.sources.fear.get("value"),coins=len(self.sources.coins.get("list",{})),source_error=self.sources.error,analyst=self.analyst.state(),fee_share=E.FEE_SHARE,
                        scanned=s["scanned"],scan_at=s["scan_at"],scan_error=s.get("scan_error",""),interval=self.interval,day_start=s["day_start"])
    def config(self):return dict(mode=self.prefs["mode"],lev=self.prefs["leverage"],guard=self.prefs["guard"],shorts=self.prefs["shorts"],fast=self.prefs["fast"],spark=self.prefs["spark"])
    def backtest_job(self):
        with self.lock:
            ok=sorted((k for k in self.cat if k in self.quotes and not self.cat[k]["pegged"]),key=lambda k:-self.quotes[k]["volume"])[:120]
            return [dict(symbol=k,base=self.cat[k]["base"],name=label(self.cat[k]["base"]),price=(q:=self.quotes[k])["last"],spread=(q["ask"]-q["bid"])/q["bid"],volume=q["volume"],shortable=self.cat[k]["shortable"],category=self.cat[k]["category"]) for k in ok]
    def backtest_loop(self):
        """Real test on two years of prices, weekly, in a separate low-priority process."""
        out=Path(self.data)/"backtest-81.json"
        try:self.past=json.loads(out.read_text())
        except (OSError,ValueError):pass
        while self.running:
            wait=60
            try:
                if self.quotes and (time.time()-(self.past or {}).get("at",0)>7*86400 or self.past.get("config")!=self.config()):
                    job=Path(self.data)/"backtest-job.json";job.write_text(dumps(dict(cache=str(Path(self.data)/"prices.sqlite"),days=730,config=self.config(),markets=self.backtest_job())))
                    p=subprocess.Popen([sys.executable,str(BASE/"backtest.py"),str(job),str(out)],preexec_fn=lambda:os.nice(10));limit=time.time()+3*3600;self.past_step="démarrage"
                    while p.poll() is None:
                        if time.time()>limit or not self.running:p.kill();p.wait();break
                        time.sleep(5)
                        try:self.past_step=Path(str(out)+".step").read_text()
                        except OSError:pass
                    self.past_step=""
                    if p.returncode==0:self.past=json.loads(out.read_text())
                    else:self.past_step="échec, nouvel essai dans une heure";wait=3600
                elif not self.quotes:wait=20
            except Exception as e:print("Test sur le passé : "+str(e)[:160],flush=True);wait=3600
            time.sleep(wait)
    def restart(self):
        with self.lock:self.store.restart();self.health={};self.seen={};self.fast_seen={};self.queue=[];self.stats_cache=(0,None)
    def control(self,action):
        if action=="restart":return self.restart()
        with self.lock:
            s=self.store.state();old=s["status"]
            transitions={"pause":({"run"},"pause"),"resume":({"pause","stop"},"run"),"stop":({"run","pause"},"closing")}
            if action not in transitions or old not in transitions[action][0]: raise ValueError("Commande incompatible avec l'état")
            s["status"]=transitions[action][1]
            if s["status"]=="closing" and not s["positions"]:s["status"]="stop"
            self.store.save(s,[E.event("SYSTÈME","—",time.time(),"Commande : "+action)])
    def statistics(self):
        with self.lock:
            s=self.store.state();out=summarize(self.store.closed(),self.store.equity_range(),E.START)
            r=[x for k,x in self.replays.items() if k in self.cat];tr=[v for x in r for v in x["trades"]]
            al=[v for x in r for v in x["all"]]
            sh=[v for x in r for v in x["short"]]
            out["replay"]=dict(short_count=len(sh),short_average=sum(sh)/len(sh) if sh else None,short_win=sum(v>0 for v in sh)/len(sh) if sh else None,all_count=len(al),all_average=sum(al)/len(al) if al else None,markets=len(r),count=len(tr),average=sum(tr)/len(tr) if tr else None,win_rate=sum(v>0 for v in tr)/len(tr) if tr else None,
                hold=sum(x["hold"] for x in r)/len(r) if r else None,days=sum(x["days"] for x in r)/len(r) if r else None)
            out["past"]=self.past;out["past_step"]=self.past_step
            out["days"]=self.store.days()
            return dict(out,total=E.equity(s),start=E.START,bench=s.get("bench"),fees=s["fees"],open=len(s["positions"]))
    def headlines(self):
        with self.lock:return dict(world=self.world,at=self.news_at,errors=self.news_errors,sources=[f[1] for f in N.FEEDS],
            items=[dict((k,i[k]) for k in ("title","source","t","link","kind","tension","mood")) | dict(resume=(i.get("ai") or {}).get("resume","")) for i in self.items[:60]])
    def healthy(self):
        beat=self.store.state()["heartbeat"];now=time.time()
        return now-max(beat,self.started)<DOWN_AFTER
    def chart(self,sym,frame):
        with self.lock:
            if sym not in self.cat: raise ValueError("Actif inconnu")
            if frame not in E.FRAMES: raise ValueError("Période inconnue")
            rows=self.store.chart(sym,frame);a=self.store.latest(sym,frame)
            if not rows or time.time()-rows[-1][0]>frame*120: self.urgent=(sym,frame)
            return dict(rows=rows,analysis=a,quote=self.quotes.get(sym),meta=dict(self.cat[sym],favorite=sym in self.prefs["favorites"],listed=sym in self.prefs["blacklist"],banned=self.banned(sym)),news=self.verdict(sym,time.time()))

def research_csv(data,frame):
    """Research only, no connection to simulated live portfolio."""
    if frame not in E.FRAMES: raise ValueError("Période non reconnue")
    rows=[]
    for r in csv.DictReader(io.StringIO(data)):
        rows.append([int(r["timestamp"]),*[float(r[k]) for k in ("open","high","low","close","volume")]])
    if len(rows)>10000:raise ValueError("10 000 bougies maximum pour le laboratoire")
    validate(rows,frame)
    if rows[-1][0]+frame*60>time.time():raise ValueError("Série future ou ouverte")
    a=E.analyze(rows,frame,time.time())
    return dict(analysis=a,rows=rows[-720:],note="Recherche CSV indépendante ; aucune position ouverte.")

SESSION=90*24*3600
PUBLIC={"/login.html","/login.js","/style.css","/manifest.webmanifest","/sw.js","/icon-180.png","/icon-192.png","/icon-512.png","/archivo.woff2"}
PRIVATE={"/index.html","/app.js"}
TYPES={".webmanifest":"application/manifest+json",".js":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".html":"text/html; charset=utf-8",".png":"image/png",".woff2":"font/woff2"}
class Gate:
    """Password page with a signed cookie: an iPhone home-screen app keeps it, unlike Basic Auth."""
    def __init__(self,store,password):
        self.password=password;self.lock=threading.Lock();self.failures=[]
        secret=store.get("session")
        if not secret:secret=secrets.token_hex(32);store.put("session",secret)
        self.key=hashlib.sha256((secret+password).encode()).digest()  # a new password closes every session
    def sign(self,exp):return str(exp)+"."+hmac.new(self.key,str(exp).encode(),hashlib.sha256).hexdigest()
    def valid(self,cookie):
        if not self.password:return True
        try:
            value=SimpleCookie(cookie or "")["atlas"].value;exp=int(value.split(".")[0])
            return exp>time.time() and hmac.compare_digest(value,self.sign(exp))
        except Exception:return False
    def login(self,password):
        now=time.time()
        with self.lock:
            self.failures=[t for t in self.failures if now-t<300]
            if len(self.failures)>=10:raise PermissionError("Trop d'essais. Réessaie dans 5 minutes.")
            if not hmac.compare_digest(str(password).encode(),self.password.encode()):
                self.failures.append(now);raise PermissionError("Mot de passe incorrect.")
        return self.sign(int(now+SESSION))

def make_handler(service,password):
    gate=Gate(service.store,password)
    class Handler(BaseHTTPRequestHandler):
        timeout=30
        def log_message(self,fmt,*args): pass
        def send(self,obj,status=200,content_type="application/json; charset=utf-8",cookie=None):
            data=obj if isinstance(obj,bytes) else dumps(obj).encode()
            zipped=len(data)>1400 and content_type[:5] not in ("image","font/") and "gzip" in self.headers.get("Accept-Encoding","")
            if zipped:data=gzip.compress(data,5)
            self.send_response(status);self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(data)))
            if zipped:self.send_header("Content-Encoding","gzip")
            if cookie is not None:
                secure="; Secure" if self.headers.get("X-Forwarded-Proto")=="https" else ""
                self.send_header("Set-Cookie",f"atlas={cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION if cookie else 0}"+secure)
            self.send_header("Cache-Control","public, max-age=2592000" if content_type=="font/woff2" else "no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy","no-referrer");self.end_headers();self.wfile.write(data)
        def file(self,name):
            f=BASE/"static"/name;self.send(f.read_bytes(),content_type=TYPES[f.suffix])
        def do_GET(self):
            p=urlparse(self.path);q=parse_qs(p.query)
            try:
                if p.path=="/health":ok=service.healthy();self.send({"ok":ok},200 if ok else 503);return
                if p.path in PUBLIC:self.file(p.path[1:]);return
                if not gate.valid(self.headers.get("Cookie")):
                    if p.path in ("/","/index.html"):self.file("login.html")
                    else:self.send({"error":"Connexion requise"},401)
                    return
                if p.path=="/api/state":self.send(service.snapshot("lite" in q))
                elif p.path=="/api/stats":self.send(service.statistics())
                elif p.path=="/api/news":self.send(service.headlines())
                elif p.path=="/api/push":self.send({"key":P.public(service.vapid)})
                elif p.path=="/api/history":self.send([{k:v for k,v in e.items() if k!="analysis"} for e in service.store.history(min(200,max(1,int(q.get("limit",[50])[0]))),max(0,int(q.get("offset",[0])[0])),int(q["before"][0]) if "before" in q else None)])
                elif p.path=="/api/event":
                    e=service.store.event(int(q["id"][0]));self.send(e or {"error":"Introuvable"},200 if e else 404)
                elif p.path=="/api/chart":self.send(service.chart(q["symbol"][0],int(q["frame"][0])))
                elif p.path=="/":self.file("index.html")
                elif p.path in PRIVATE:self.file(p.path[1:])
                else:self.send({"error":"Introuvable"},404)
            except (ValueError,KeyError,IndexError) as e:self.send({"error":str(e)},400)
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception:self.send({"error":"Service indisponible"},503)
        def do_POST(self):
            # No CORS. Require JSON and reject cross-origin requests (CSRF).
            if self.headers.get("Origin") and urlparse(self.headers["Origin"]).netloc!=self.headers.get("Host"):
                self.send({"error":"Origine refusée"},403);return
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":
                self.send({"error":"JSON requis"},415);return
            try:
                signed_in=gate.valid(self.headers.get("Cookie"))
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=(5_000_000 if signed_in else 2000):raise ValueError("Taille de requête invalide")
                payload=json.loads(self.rfile.read(n))
                if not isinstance(payload,dict):raise ValueError("Requête invalide")
                if self.path=="/api/login":self.send({"ok":True},cookie=gate.login(payload.get("password","")))
                elif not signed_in:self.send({"error":"Connexion requise"},401)
                elif self.path=="/api/logout":self.send({"ok":True},cookie="")
                elif self.path=="/api/control":service.control(payload["action"]);self.send({"ok":True})
                elif self.path=="/api/prefs":service.set_pref(payload);self.send({"ok":True})
                elif self.path=="/api/cancel-order":service.cancel_order(payload["symbol"]);self.send({"ok":True})
                elif self.path=="/api/subscribe":service.subscribe(payload);self.send({"ok":True})
                elif self.path=="/api/unsubscribe":service.unsubscribe(payload.get("endpoint"));self.send({"ok":True})
                elif self.path=="/api/push-test":self.send(service.deliver(dict(title="Atlas",body="Les notifications marchent. Je te préviens à chaque trade.",tag="test",url="/")))
                elif self.path=="/api/research": self.send(research_csv(payload["csv"],int(payload["frame"])))
                else:self.send({"error":"Introuvable"},404)
            except PermissionError as e:time.sleep(.5);self.send({"error":str(e)},403)
            except (ValueError,KeyError,TypeError) as e:self.send({"error":str(e)},400)
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception:self.send({"error":"Service indisponible"},503)
    return Handler

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--demo",action="store_true");parser.add_argument("--port",type=int,default=int(os.environ.get("PORT","8080")))
    parser.add_argument("--host",default=os.environ.get("ATLAS_HOST","127.0.0.1"));parser.add_argument("--data",default=os.environ.get("ATLAS_DATA","data"))
    parser.add_argument("--interval",type=int,default=30)
    args=parser.parse_args();demo=args.demo or os.getenv("ATLAS_DEMO")=="1";password=os.environ.get("ATLAS_PASSWORD","")
    if args.host not in ("127.0.0.1","::1","localhost") and (len(password)<12 or password=="CHANGE-ME-TO-A-UNIQUE-PASSWORD"):parser.error("Définir ATLAS_PASSWORD (12 caractères minimum) pour une écoute réseau.")
    path=Path(args.data);path.mkdir(parents=True,exist_ok=True)
    # New file: the 2.0 portfolio in euros stays untouched next to it.
    store=Store(path/("demo-usd.sqlite" if demo else "atlas-usd.sqlite"))
    svc=Service(store,Demo() if demo else Kraken(),demo,max(10,args.interval));svc.data=str(path)
    server=ThreadingHTTPServer((args.host,args.port),make_handler(svc,password))
    threading.Thread(target=svc.quote_loop,daemon=True).start()
    threading.Thread(target=svc.scan_loop,daemon=True).start()
    threading.Thread(target=svc.push_loop,daemon=True).start()
    if not demo:[threading.Thread(target=x,daemon=True).start() for x in (svc.news_loop,svc.sources_loop,svc.backtest_loop)]
    print(f"Atlas 8.1 · simulation {'DÉMO' if demo else 'Kraken lecture seule'} · http://{args.host}:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:svc.running=False;server.server_close()
if __name__=="__main__":main()
