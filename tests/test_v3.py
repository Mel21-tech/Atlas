"""News, notifications, statistics, preferences and login. No network."""
import sys,pathlib,unittest,time,tempfile,json,threading,base64,urllib.request,urllib.error
from email.utils import format_datetime
from datetime import datetime,timezone
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import engine as E, news as N, push as P, server as S, market as M
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
NOW=time.time()
def feed(titles,age=600):
    d=format_datetime(datetime.fromtimestamp(NOW-age,timezone.utc))
    return ("<rss version='2.0'><channel><title>x</title>"+"".join(f"<item><title>{t}</title><link>https://example.org/{i}</link><pubDate>{d}</pubDate></item>" for i,t in enumerate(titles))+"</channel></rss>").encode()
def items(titles,kind):return N.parse(feed(titles),"T",kind,NOW)
def verdict(crypto,world,base="SOL",cat="Crypto",history=()):
    all_=items(crypto,"crypto")+items(world,"monde");return N.assess(all_,N.climate(all_,list(history),NOW),base,cat,NOW)
QUIET=["Museum opens in Lisbon","Football final draws crowd","New train line in Spain","Chef wins cooking prize","Festival returns to Rio","Scientists map ocean floor"]
WAR=["Missile strikes hit capital","Army invades neighbour","Airstrikes kill dozens","Nuclear attack threat grows","Coup in progress","Bombing in market"]
class News(unittest.TestCase):
    def test_scores(self):
        self.assertEqual(N.tension_of("Ceasefire agreed after war"),0);self.assertEqual(N.tension_of("Army invades neighbour"),3)
        self.assertGreater(N.mood_of("SEC approves Solana ETF"),0);self.assertLess(N.mood_of("Solana bridge hacked"),0)
        self.assertEqual(N.tension_of("Award for software warmth"),0)
    def test_countries(self):
        i=items(["U.S. and Iran talks in Paris","They told us everything"],"monde")
        self.assertEqual(set(i[0]["countries"]),{"États-Unis","Iran","France"});self.assertEqual(i[1]["countries"],[])
    def test_verdicts(self):
        v=verdict([],QUIET);self.assertFalse(v["block"]);self.assertEqual(v["factor"],1)
        v=verdict(["Solana bridge hacked for $50M"],QUIET);self.assertTrue(v["block"]);self.assertEqual(len(v["titles"]),1)
        self.assertFalse(verdict(["Solana bridge hacked for $50M"],QUIET,"BTC")["block"])
        self.assertTrue(verdict([],WAR)["block"]);self.assertFalse(verdict([],WAR,"PAXG","Or")["block"])
        self.assertLessEqual(verdict(["Solana ETF approved, price soars to record high"]*2,QUIET)["factor"],1)
        self.assertFalse(N.assess([],N.climate([],[],NOW),"BTC","Crypto",NOW)["known"])
    def test_company_breach_is_not_bitcoin(self):
        v=verdict(["Bitcoin wallet provider Casa warns of phishing after customer data breach"],QUIET,"BTC");self.assertFalse(v["block"]);self.assertEqual(v["factor"],1)
    def test_baseline_learns(self):
        # The same violent day is not "extreme" when it is the usual level.
        level=lambda h:N.climate(items(WAR,"monde"),h,NOW)["level"]
        self.assertEqual(level([]),"Extrême");self.assertEqual(level([[NOW-i*3600,.9] for i in range(60)]),"Normal")
    def test_parse_refuses_dtd_and_old(self):
        with self.assertRaises(ValueError):N.parse(b"<!DOCTYPE x><rss/>","T","monde",NOW)
        self.assertEqual(N.parse(feed(["Old"],age=5*86400),"T","monde",NOW),[])
        self.assertEqual(N.parse(feed(["A"]).replace(b"https://example",b"javascript:x"),"T","monde",NOW)[0]["link"],"")
class Push(unittest.TestCase):
    def test_encryption_roundtrip(self):
        ua=ec.generate_private_key(ec.SECP256R1());auth=b"0123456789abcdef";pub=P.point(ua.public_key())
        body=P.encrypt("Gagné é".encode(),P.b64(pub),P.b64(auth))
        salt,own=body[:16],body[21:86];self.assertEqual(body[20],65)
        shared=ua.exchange(ec.ECDH(),ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),own))
        ikm=P._hkdf(auth,shared,b"WebPush: info\0"+pub+own,32)
        out=AESGCM(P._hkdf(salt,ikm,b"Content-Encoding: aes128gcm\0",16)).decrypt(P._hkdf(salt,ikm,b"Content-Encoding: nonce\0",12),body[86:],None)
        self.assertEqual(out,"Gagné é".encode()+b"\x02")
        try:import http_ece
        except ImportError:return
        self.assertEqual(http_ece.decrypt(body,private_key=ua,auth_secret=auth,version="aes128gcm"),"Gagné é".encode())
    def test_token(self):
        key=P.new_key();h,b,s=P.token("https://web.push.apple.com/abc",key,NOW).split(".")
        self.assertEqual(json.loads(P.unb64(b))["aud"],"https://web.push.apple.com")
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        from cryptography.hazmat.primitives import hashes
        raw=P.unb64(s);sig=encode_dss_signature(int.from_bytes(raw[:32],"big"),int.from_bytes(raw[32:],"big"))
        P.load(key).public_key().verify(sig,(h+"."+b).encode(),ec.ECDSA(hashes.SHA256()))
    def test_only_known_services(self):
        ok=dict(p256dh=P.public(P.new_key()),auth=P.b64(b"x"*16));P.check(dict(endpoint="https://web.push.apple.com/a",keys=ok))
        for bad in ("http://web.push.apple.com/a","https://127.0.0.1/","https://push.apple.com.evil.test/","https://evilpush.apple.com.x/","https://web.push.apple.com:8080/"):
            with self.assertRaises(ValueError):P.check(dict(endpoint=bad,keys=ok))
class Base(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.store=S.Store(pathlib.Path(self.dir.name)/"t.sqlite");self.svc=S.Service(self.store,M.Demo(),True);self.svc.quote_cycle()
    def tearDown(self):self.store.db.close();self.dir.cleanup()
    def sent(self):
        out=[]
        while not self.svc.outbox.empty():out.append(self.svc.outbox.get())
        return out
    def signal(self,sym):
        q=self.svc.quotes[sym];p=q["last"]
        return {"choice":E.TREND,"frame":240,"style":"Tendance longue","bar":time.time()-14400-60,"features":{"atr":p*.01,"price":p,"resistance":p*.99},"explanation":"x","chart":[],"evidence":[],"cautions":[]}
class Flow(Base):
    def trade(self,sym="DEMO-B",frame=240):
        old=E.analyze;E.analyze=lambda *a:self.signal(sym);self.svc.pick=lambda:(sym,frame)
        try:self.svc.scan()
        finally:E.analyze=old
        return self.store.latest(sym,frame)
    def test_entry_and_exit_are_notified_and_counted(self):
        self.sent();a=self.trade();self.assertEqual(a["decision"],"ACHAT")
        n=self.sent();self.assertEqual(len(n),1);self.assertIn("DEMO-B",n[0]["title"]);self.assertIn("tendance de fond",n[0]["body"])
        s=self.store.state();s["positions"]["DEMO-B"]["take"]=.01;self.store.save(s,[]);self.svc.quote_cycle()
        n=self.sent();self.assertEqual(len(n),1);self.assertIn("objectif",n[0]["body"])
        d=self.svc.statistics();self.assertEqual(d["count"],1);self.assertEqual(d["markets"][0]["name"],"DEMO-B");self.assertAlmostEqual(d["net"],d["total"]-1000,places=6)
    def test_short_frames_never_trade(self):
        old=self.signal
        def short(sym):a=old(sym);a.update(frame=60,choice="Cassure",bar=int(time.time()//3600)*3600-3600);return a
        self.signal=short;a=self.trade(frame=60);self.assertIn("observation seulement",a["decision"]);self.assertEqual(self.store.state()["positions"],{})
    def test_too_late_and_too_early(self):
        old=self.signal
        def make(**k):
            def g(sym):
                a=old(sym)
                if "age" in k:a["bar"]-=k["age"]
                p=a["features"]["price"]
                if "ref" in k:a["features"]["price"]=p*k["ref"]
                if "top" in k:a["features"]["resistance"]=p*k["top"]
                return a
            return g
        for k,text in ((dict(age=3600),"Trop tard"),(dict(ref=.98),"Trop tard"),(dict(top=1.01),"Trop tôt")):
            self.signal=make(**k);self.assertIn(text,self.trade()["decision"],k)
        self.signal=old;self.assertEqual(self.trade()["decision"],"ACHAT")
    def test_stop_follows_and_cooldown(self):
        self.sent();self.trade();s=self.store.state();p=s["positions"]["DEMO-B"]
        self.assertIsNone(p["take"]);self.assertIsNone(p["expires"]);self.assertIn("remonte tout seul",self.sent()[0]["body"])
        q=dict(self.svc.quotes);up=dict(q["DEMO-B"],bid=p["entry"]*1.2,ask=p["entry"]*1.2)
        E.manage(s,{"DEMO-B":up},time.time(),"x");self.assertGreater(s["positions"]["DEMO-B"]["stop"],p["entry"])
        s=self.store.state();s["positions"]["DEMO-B"]["stop"]=1e9;self.store.save(s,[]);self.svc.quote_cycle()
        self.assertIn("Leçon",self.sent()[0]["body"]);self.assertEqual(len(self.svc.statistics()["lessons"]),1)
        s=self.store.state();s["last_signal"]={};self.store.save(s,[])
        self.assertIn("pause de 5 jours",self.trade()["decision"]);self.assertEqual(self.trade("DEMO-C")["decision"],"ACHAT")
    def test_market_guard(self):
        self.svc.demo=False;day=int(time.time()//86400)*86400;self.svc.regime={day:False};self.svc.regime_at=time.time()
        self.assertIn("marché global en baisse",self.trade()["decision"])
        self.svc.regime={};self.assertIn("pas encore connu",self.trade()["decision"])
        self.svc.set_pref(dict(guard=False));self.assertEqual(self.trade()["decision"],"ACHAT")
        days=[[i*86400,0,0,0,100+i if i<150 else 50,0] for i in range(160)];r=E.regime(days)
        self.assertTrue(r[120*86400]);self.assertFalse(r[155*86400]);self.assertTrue(r[150*86400]);self.assertNotIn(50*86400,r)
    def test_pegged_token_keeps_quotes_but_is_never_bought(self):
        self.trade();self.svc.cat["DEMO-B"]["pegged"]=True;self.svc.quote_cycle();self.assertIn("DEMO-B",self.svc.quotes)
        self.assertNotIn("DEMO-B",self.svc.trend_markets());self.assertEqual(self.trade("DEMO-C")["decision"],"ACHAT")
    def test_calm_market_is_refused(self):
        rows=[[i*14400,1+i*1e-6,1+i*1e-6+1e-6,1+i*1e-6-1e-6,1+i*1e-6+5e-7,100.] for i in range(260)];rows[-1][2:6]=[1.001,1.0002,1.001,900.]
        a=E.analyze(rows,240,rows[-1][0]+14400);self.assertIsNone(a["choice"]);self.assertIn("trop peu",a["explanation"])
    def test_lessons(self):
        f=lambda **k:S.lesson(**dict(dict(net=-1,frame=240,atr=2,price=100,bar=0,opened=14460,high=101,entry=100,risk=6),**k))
        self.assertEqual([f(net=1),f(atr=.01),f(frame=60),f(opened=20000),f(high=107),f(),f(high=104),f(high=None)],[None,"calme","court","tard","rendu","faux","retour","retour"])
    def test_schedule_puts_tradable_markets_first(self):
        real=time.time;base=(int(real()//14400)*14400)+60
        try:
            time.time=lambda:base;got=[self.svc.pick() for _ in range(6)]
        finally:time.time=real
        self.assertEqual({x[0] for x in got},set(self.svc.cat));self.assertEqual({x[1] for x in got},{240})
    def test_blacklist_memes_and_news(self):
        self.svc.set_pref(dict(symbol="DEMO-B",list="blacklist"));self.assertIn("liste noire",self.trade()["decision"])
        self.svc.set_pref(dict(symbol="DEMO-B",list="favorites"));self.assertEqual(self.svc.prefs["blacklist"],[])
        self.svc.set_pref(dict(memes=True));self.assertIn("liste noire",self.trade("DEMO-F")["decision"])
        self.svc.news_at=time.time();self.svc.items=items(WAR,"monde");self.svc.world=N.climate(self.svc.items,[],NOW)
        self.assertIn("tension mondiale extrême",self.trade()["decision"]);self.assertEqual(self.store.state()["positions"],{})
        self.assertEqual(S.Service(self.store,M.Demo(),True).prefs["favorites"],["DEMO-B"])
    def test_blacklisted_position_keeps_stop(self):
        self.trade();self.svc.set_pref(dict(symbol="DEMO-B",list="blacklist"));s=self.store.state();s["positions"]["DEMO-B"]["stop"]=1e9;self.store.save(s,[])
        self.svc.quote_cycle();self.assertEqual(self.store.state()["positions"],{})
    def test_down_and_restart_alerts(self):
        s=self.store.state();s["heartbeat"]=time.time()-7200;self.store.save(s,[])
        svc=self.svc=S.Service(self.store,M.Demo(),True);svc.quote_cycle();self.assertIn("120 min",[m for m in self.sent() if m["tag"]=="panne"][0]["body"])
        svc.quote_cycle();self.assertFalse([m for m in self.sent() if m["tag"]=="panne"])
        self.assertTrue(svc.healthy());svc.started-=9999;s=self.store.state();s["heartbeat"]-=9999;self.store.save(s,[]);self.assertFalse(svc.healthy())
    def test_evening_summary_once(self):
        s=self.store.state();self.store.put("summary",None);self.sent()
        noon=datetime.now(S.PARIS).replace(hour=12).timestamp();eve=datetime.now(S.PARIS).replace(hour=20,minute=1).timestamp()
        self.svc.daily(s,noon);self.assertEqual(self.sent(),[]);self.svc.daily(s,eve);self.svc.daily(s,eve+60);self.assertEqual(len(self.sent()),1)
    def test_benchmark(self):
        s=self.store.state();self.assertLess(s["bench"],1000);self.assertGreater(s["bench"],985);self.assertEqual(len(self.store.stats()["curve"][0]),3)
class Catalog(unittest.TestCase):
    def test_usd_forex_gold(self):
        r=lambda ws,**k:dict(dict(wsname=ws,status="online",aclass_base="currency",aclass_quote="currency",ordermin="1",lot_decimals=8,costmin="0.5"),**k)
        k=M.Kraken();k.get=lambda e:{"XXBTZUSD":r("XBT/USD"),"XBTEUR":r("XBT/EUR"),"ZEURZUSD":r("EUR/USD"),"PAXGUSD":r("PAXG/USD"),"USDTZUSD":r("USDT/USD"),"XDGUSD":r("XDG/USD"),"AAPLx":r("AAPLx/USD",aclass_base="tokenized_asset")}
        c=k.catalog();self.assertEqual({m["name"]:m["category"] for m in c.values()},{"BTC/USD":"Crypto","EUR/USD":"Devise","PAXG/USD":"Or","DOGE/USD":"Crypto"});self.assertTrue(c["XDGUSD"]["meme"])
class Login(Base):
    def test_gate(self):
        srv=ThreadingHTTPServer(("127.0.0.1",0),S.make_handler(self.svc,"un-vrai-mot-de-passe"));threading.Thread(target=srv.serve_forever,daemon=True).start();url="http://127.0.0.1:%d"%srv.server_port
        def call(path,body=None,cookie=None):
            h={"Content-Type":"application/json","X-Forwarded-Proto":"https"}
            if cookie:h["Cookie"]=cookie
            try:r=urllib.request.urlopen(urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers=h),timeout=5);return r.status,r.read(),r.headers
            except urllib.error.HTTPError as e:return e.code,e.read(),e.headers
        try:
            self.assertIn(b'id="login"',call("/")[1]);self.assertEqual(call("/health")[0],200)
            for p in ("/api/state","/api/news","/api/stats","/api/push","/app.js"):self.assertEqual(call(p)[0],401,p)
            for p in ("/manifest.webmanifest","/sw.js","/icon-180.png"):self.assertEqual(call(p)[0],200,p)
            self.assertEqual(call("/api/control",{"action":"pause"})[0],401);self.assertEqual(call("/api/login",{"password":"faux"})[0],403)
            st,_,h=call("/api/login",{"password":"un-vrai-mot-de-passe"});c=h["Set-Cookie"];self.assertEqual(st,200)
            for flag in ("HttpOnly","Secure","SameSite=Lax"):self.assertIn(flag,c)
            c=c.split(";")[0];self.assertEqual(call("/api/state",cookie=c)[0],200);self.assertIn(b"PORTEFEUILLE",call("/",cookie=c)[1])
            self.assertEqual(call("/api/state",cookie=c[:-2]+"zz")[0],401);self.assertFalse(S.Gate(self.store,"autre-mot-de-passe").valid(c))
            for _ in range(9):call("/api/login",{"password":"faux"})
            self.assertIn("5 minutes",call("/api/login",{"password":"un-vrai-mot-de-passe"})[1].decode())
        finally:srv.shutdown();srv.server_close()
if __name__=="__main__":unittest.main(verbosity=1)
