"""Run: python server.py [--demo]. A durable paper engine, separate from HTTP."""
import os, argparse, threading, time, sqlite3, json, hmac, base64, mimetypes, csv, io, math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import engine as E
from market import Kraken, Demo, validate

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
        CREATE TABLE IF NOT EXISTS equity (t INTEGER PRIMARY KEY, value REAL NOT NULL);
        """)
        if not self.db.execute("SELECT id FROM state").fetchone(): self.save(E.fresh(),[])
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
                self.db.execute("INSERT OR REPLACE INTO equity VALUES(?,?)",(int(s["heartbeat"]//60)*60,E.equity(s)))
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
            curve=self.db.execute("SELECT * FROM equity ORDER BY t DESC LIMIT 1000").fetchall()
            analyzed=self.db.execute("SELECT count(DISTINCT symbol) FROM analyses").fetchone()[0]
            return dict(events=n,closed=rs[0],net=rs[1],wins=rs[2],analyzed=analyzed,
                curve=[list(r) for r in reversed(curve)])

class Service:
    def __init__(self,store,feed,demo,interval=30):
        self.store=store; self.feed=feed; self.demo=demo; self.interval=interval
        self.cat={};self.quotes={};self.cat_at=0;self.queue=[];self.scan_index=0;self.priority_index=0;self.urgent=None;self.running=True
        self.lock=threading.RLock()
    def quote_cycle(self):
        now=time.time()
        if not self.cat or now-self.cat_at>3600:
            cat=self.feed.catalog()
            if not cat: raise RuntimeError("Catalogue vide")
            with self.lock: self.cat=cat;self.cat_at=now
        q=self.feed.quotes(self.cat)
        if not q: raise RuntimeError("Aucune cotation disponible")
        now=time.time()
        with self.lock:
            self.quotes=q
            s=self.store.state(); s["heartbeat"]=now;s["last_error"]="";s["catalog"]=len(self.cat);s["cycle"]+=1
            es=E.manage(s,q,now,datetime.fromtimestamp(now,PARIS).date().isoformat())
            self.store.save(s,es)
    def pick(self):
        # Priority lane: liquid pairs and open positions, plus a bounded
        # chart request lane. Remaining slots rotate the entire quoted universe.
        if self.urgent and self.scan_index%5==0:
            out=self.urgent; self.urgent=None; self.scan_index+=1; return out
        symbols=sorted(self.cat,key=lambda x:self.quotes.get(x,{}).get("volume",0),reverse=True)
        if self.scan_index%3==0 and symbols:
            open_symbols=list(self.store.state()["positions"])
            priority=list(dict.fromkeys(open_symbols+symbols[:16]))
            jobs=[(sym,f) for sym in priority if sym in self.quotes for f in (15,5,60)]
            if jobs:
                job=jobs[self.priority_index%len(jobs)];self.priority_index+=1;self.scan_index+=1;return job
        if not self.queue:
            self.queue=[(sym,f) for sym in symbols for f in E.FRAMES if sym in self.quotes]
        if not self.queue:return None
        self.scan_index+=1;return self.queue.pop(0)
    def scan(self):
        with self.lock: job=self.pick()
        if not job:return
        sym,frame=job
        if sym not in self.cat:return
        rows=self.feed.bars(sym,frame)
        now=time.time()
        if rows[-1][0]+frame*60>now or now-rows[-1][0]>frame*120: raise ValueError("Dernière bougie périmée ou ouverte")
        # Save any fully closed market chart; calculate model independently.
        a=E.analyze(rows,frame,now)
        if a is None:return
        with self.lock:
            s=self.store.state();s["scan_at"]=now;s["scanned"]+=1;s["scan_error"]=""
            # Reuse only fresh, complete quotes and refuse if any open position is unpriced.
            events=[]; q=self.quotes.get(sym)
            # Guard based on actual paper outcomes. This veto does not alter historical scores.
            if a["choice"]:
                outcomes=self.store.recent_outcomes(sym,frame,a["choice"])
                a["paper_feedback"]={"count":len(outcomes),"net":sum(outcomes)}
                if len(outcomes)>=8 and sum(outcomes)<0:
                    a["explanation"]="Stratégie suspendue : bilan des dernières opérations fictives négatif."
                    a["choice"]=None
            fresh=q and now-q["at"]<=45 and all(k in self.quotes and now-self.quotes[k]["at"]<=45 for k in s["positions"])
            if fresh:
                e,why=E.enter(s,sym,q,a,now,self.cat[sym]["minimum"],self.cat[sym]["decimals"],self.cat[sym]["costmin"])
                if e: events.append(e);a["decision"]="ACHAT"
                else:a["decision"]="REFUS · "+str(why)
            else:a["decision"]="REFUS · flux incomplet ou périmé"
            self.store.save(s,events,(sym,frame,a),(sym,frame,rows))
    def quote_loop(self):
        while self.running:
            t=time.monotonic()
            try:self.quote_cycle()
            except Exception as e:
                with self.lock:
                    self.quotes={};s=self.store.state();s["last_error"]="Flux indisponible : "+str(e)[:160];self.store.save(s,[])
            time.sleep(max(1,self.interval-(time.monotonic()-t)))
    def scan_loop(self):
        while self.running:
            t=time.monotonic()
            with self.lock:available=bool(self.quotes)
            if available:
                try:
                    self.scan()
                except Exception as e:
                    with self.lock:
                        s=self.store.state();s["scan_error"]="Analyse non terminée : "+str(e)[:160];self.store.save(s,[])
                    time.sleep(3)
            time.sleep(max(.1,2.5-(time.monotonic()-t)))
    def snapshot(self):
        with self.lock:
            s=self.store.state();stats=self.store.stats(); now=time.time()
            markets=[]
            for key,meta in self.cat.items():
                q=self.quotes.get(key)
                markets.append(dict(meta,**(q or {}),position=key in s["positions"]))
            markets.sort(key=lambda m:(not m["position"],-m.get("volume",0),m["name"]))
            positions=[]
            for k,p in s["positions"].items():
                q=self.quotes.get(k)
                positions.append(dict(p,symbol=k,name=self.cat.get(k,{}).get("name",k),mark=s["marks"].get(k,p["entry"]),
                    fresh=bool(q and now-q["at"]<90),net=p["qty"]*E.fee_price(s["marks"].get(k,p["entry"]),"sell")*(1-E.FEE)-p["budget"]))
            return dict(version="2.0",demo=self.demo,at=now,heartbeat=s["heartbeat"],last_error=s["last_error"],status=s["status"],cash=s["cash"],
                        total=E.equity(s),fees=s["fees"],peak=s["peak"],positions=positions,markets=markets,stats=stats,
                        scanned=s["scanned"],scan_at=s["scan_at"],scan_error=s.get("scan_error",""),interval=self.interval,day_start=s["day_start"])
    def control(self,action):
        with self.lock:
            s=self.store.state();old=s["status"]
            transitions={"pause":({"run"},"pause"),"resume":({"pause","stop"},"run"),"stop":({"run","pause"},"closing")}
            if action not in transitions or old not in transitions[action][0]: raise ValueError("Commande incompatible avec l'état")
            s["status"]=transitions[action][1]
            if s["status"]=="closing" and not s["positions"]:s["status"]="stop"
            self.store.save(s,[E.event("SYSTÈME","—",time.time(),"Commande : "+action)])
    def chart(self,sym,frame):
        with self.lock:
            if sym not in self.cat: raise ValueError("Actif inconnu")
            if frame not in E.FRAMES: raise ValueError("Période inconnue")
            rows=self.store.chart(sym,frame);a=self.store.latest(sym,frame)
            if not rows or time.time()-rows[-1][0]>frame*120: self.urgent=(sym,frame)
            return dict(rows=rows,analysis=a,quote=self.quotes.get(sym),meta=self.cat[sym])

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

def make_handler(service,username,password):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,fmt,*args): pass
        def auth(self):
            if not password:return True
            auth=self.headers.get("Authorization","")
            expected="Basic "+base64.b64encode((username+":"+password).encode()).decode()
            if hmac.compare_digest(auth,expected):return True
            self.send_response(401);self.send_header("WWW-Authenticate",'Basic realm="Atlas privé", charset="UTF-8"'.replace("privé","prive"));self.send_header("Content-Length","0");self.end_headers();return False
        def send(self,obj,status=200,content_type="application/json; charset=utf-8"):
            data=obj if isinstance(obj,bytes) else dumps(obj).encode()
            self.send_response(status);self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy","no-referrer");self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if not self.auth():return
            p=urlparse(self.path);q=parse_qs(p.query)
            try:
                if p.path=="/api/state":self.send(service.snapshot())
                elif p.path=="/api/history":self.send(service.store.history(min(200,max(1,int(q.get("limit",[50])[0]))),max(0,int(q.get("offset",[0])[0])),int(q["before"][0]) if "before" in q else None))
                elif p.path=="/api/event":
                    e=service.store.event(int(q["id"][0]));self.send(e or {"error":"Introuvable"},200 if e else 404)
                elif p.path=="/api/chart":self.send(service.chart(q["symbol"][0],int(q["frame"][0])))
                elif p.path in ("/","/index.html","/app.js","/style.css"):
                    f=BASE/"static"/("index.html" if p.path=="/" else p.path[1:])
                    self.send(f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0]+"; charset=utf-8")
                else:self.send({"error":"Introuvable"},404)
            except (ValueError,KeyError,IndexError) as e:self.send({"error":str(e)},400)
            except Exception:self.send({"error":"Service indisponible"},503)
        def do_POST(self):
            if not self.auth():return
            # No CORS. Require JSON and reject cross-origin requests (CSRF).
            if self.headers.get("Origin") and urlparse(self.headers["Origin"]).netloc!=self.headers.get("Host"):
                self.send({"error":"Origine refusée"},403);return
            if self.headers.get("Content-Type","").split(";")[0]!="application/json":
                self.send({"error":"JSON requis"},415);return
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=5_000_000:raise ValueError("Taille de requête invalide")
                payload=json.loads(self.rfile.read(n))
                if self.path=="/api/control":service.control(payload["action"]);self.send({"ok":True})
                elif self.path=="/api/research": self.send(research_csv(payload["csv"],int(payload["frame"])))
                else:self.send({"error":"Introuvable"},404)
            except (ValueError,KeyError,TypeError) as e:self.send({"error":str(e)},400)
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
    store=Store(path/("demo.sqlite" if demo else "atlas.sqlite"))
    svc=Service(store,Demo() if demo else Kraken(),demo,max(10,args.interval))
    server=ThreadingHTTPServer((args.host,args.port),make_handler(svc,os.getenv("ATLAS_USER","atlas"),password))
    threading.Thread(target=svc.quote_loop,daemon=True).start()
    threading.Thread(target=svc.scan_loop,daemon=True).start()
    print(f"Atlas 2.0 · simulation {'DÉMO' if demo else 'Kraken lecture seule'} · http://{args.host}:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:svc.running=False;server.server_close()
if __name__=="__main__":main()
