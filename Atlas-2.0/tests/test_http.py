"""Integration test: no browser or network Kraken required."""
import pathlib,sys,subprocess,tempfile,time,urllib.request,urllib.error,json,csv,io
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from market import Demo
URL="http://127.0.0.1:8128"
def get(path):
    with urllib.request.urlopen(URL+path,timeout=5) as r: return json.load(r)
def post(path,body,origin=None):
    headers={"Content-Type":"application/json"}
    if origin:headers["Origin"]=origin
    r=urllib.request.Request(URL+path,data=json.dumps(body).encode(),headers=headers)
    with urllib.request.urlopen(r,timeout=10) as res:return json.load(res)
def start(folder):
    p=subprocess.Popen([sys.executable,str(ROOT/"server.py"),"--demo","--port","8128","--data",folder,"--interval","10"],stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    for i in range(100):
        try:
            s=get("/api/state")
            if s["scanned"] and s["heartbeat"]:return p,s
        except Exception:pass
        time.sleep(.15)
    p.terminate();p.wait();raise RuntimeError("Server startup failed")
with tempfile.TemporaryDirectory() as t:
    p,s=start(t)
    try:
        assert len(s["markets"])==6 and s["demo"]
        for path in ("/","/app.js","/style.css"):
            with urllib.request.urlopen(URL+path) as r: assert r.status==200 and len(r.read())>100
        symbol=s["markets"][0]["symbol"]
        a=get("/api/chart?symbol="+symbol+"&frame=15")
        assert "rows" in a
        time.sleep(3.2)
        assert get("/api/state")["scanned"]>s["scanned"],"Independent scan failed"
        post("/api/control",{"action":"pause"});assert get("/api/state")["status"]=="pause"
        try:
            post("/api/control",{"action":"resume"},"https://other.invalid")
            raise AssertionError("Cross-origin control accepted")
        except urllib.error.HTTPError as e:assert e.code==403
        rows=Demo().bars("DEMO-A",15)
        buf=io.StringIO();w=csv.writer(buf);w.writerow(["timestamp","open","high","low","close","volume"]);w.writerows(rows)
        r=post("/api/research",{"csv":buf.getvalue(),"frame":15});assert len(r["analysis"]["models"])==3
        assert get("/api/history?limit=10")[0]["reason"]=="Commande : pause"
        print("HTTP, scan sans navigateur, recherche CSV, pause, historique et CSRF : OK")
    finally:p.terminate();p.wait()
    p,s2=start(t)
    try:assert s2["status"]=="pause";assert get("/api/history")[0]["reason"]=="Commande : pause"
    finally:p.terminate();p.wait()
    print("Redémarrage persistant : OK")
