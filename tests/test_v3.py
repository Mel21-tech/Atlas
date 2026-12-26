"""News, notifications, statistics, preferences and login. No network."""
import math,calendar,io,sys,pathlib,unittest,time,tempfile,json,threading,base64,urllib.request,urllib.error
from email.utils import format_datetime
from datetime import datetime,timezone
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import engine as E, fast as F, news as N, push as P, server as S, market as M, analyst as A, backtest as B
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
class FakeSources:
    error="";coins=dict(list={});fear=dict(value=50,at=time.time());value=None
    def project(self,base,price):return dict(name="Projet",market_cap=5e9,market_cap_rank=20,fully_diluted_valuation=6e9,ath_change_percentage=-40,detail=dict(born="2017-01-01",categories=["Paiement"])) if self.value is None else self.value
class Base(unittest.TestCase):
    def fake_sources(self,news=True):
        self.svc.sources=FakeSources();self.svc.replays={k:dict(trades=[.1],short=[],all=[],hold=0,days=80,at=time.time()) for k in self.svc.cat}
        if news and not self.svc.items:self.svc.items=items(QUIET,"monde");self.svc.world=N.climate(self.svc.items,[],NOW)
        self.svc.news_at=time.time()
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.store=S.Store(pathlib.Path(self.dir.name)/"t.sqlite");self.svc=S.Service(self.store,M.Demo(),True);self.svc.prefs["fast"]=False;self.svc.quote_cycle()
    def tearDown(self):self.store.db.close();self.dir.cleanup()
    def sent(self):
        out=[]
        while not self.svc.outbox.empty():out.append(self.svc.outbox.get())
        return out
    def signal(self,sym):
        q=self.svc.quotes[sym];p=q["last"]
        return {"choice":E.TREND,"frame":240,"style":"Tendance longue","bar":time.time()-14400-60,"setup":None,"level":p,"features":{"atr":p*.01,"price":p,"resistance":p*.9995,"support":p*.95,"volume_ratio":2,"sma50d":p*.9},"explanation":"x","chart":[],"evidence":[],"cautions":[]}
class Quick(Base):
    def feats(self,**k):return dict(dict(price=100.,vol=.01,atr=1.,low72=90.,low24=95.,high24=105.,high168=110.,hour=0.,day=0.,week=0.,up50=True,up7=True,btc50=True,btc7=True,strength=0.),**k)
    def test_rules(self):
        r=lambda **k:F.rule(self.feats(**k))
        self.assertIsNone(r());self.assertEqual(r(btc50=False,btc7=False,low72=101.),F.DROP);self.assertEqual(r(btc50=False,low24=101.),F.DROP);self.assertIsNone(r(btc50=False,btc7=False,low24=101.));self.assertIsNone(r(low72=101.));self.assertIsNone(r(high168=99.,strength=2.))
        self.assertEqual(r(day=-1.5),F.DIP);self.assertIsNone(r(day=-1.5,btc7=False));self.assertEqual(r(hour=3.),F.SPARK_UP);self.assertEqual(r(btc50=False,btc7=False,up50=False,hour=-3.),F.SPARK_DOWN)
    def test_levels_only_use_previous_candles(self):
        import random
        g=random.Random(3);p=100.;rows=[]
        for i in range(1500):
            o=p;p*=math.exp(g.gauss(0,.01));rows.append([i*3600,o,max(o,p)*1.001,min(o,p)*.999,p,1.])
        f=F.series(rows)[-1];self.assertAlmostEqual(f["low72"],min(r[3] for r in rows[-73:-1]));self.assertAlmostEqual(f["high168"],max(r[2] for r in rows[-169:-1]))
        r=[math.log(b[4]/a[4]) for a,b in zip(rows[-169:],rows[-168:])];self.assertAlmostEqual(f["vol"],math.sqrt(sum(x*x for x in r)/168));short=F.series(rows[-420:],math.exp(sum(math.log(r[4]) for r in rows[-1200:])/1200))[-1]
        for k in f:self.assertAlmostEqual(float(f[k]),float(short[k]),places=7)
    def go(self,name,sym="DEMO-B"):
        s=self.store.state();q=self.svc.quotes[sym];p=q["last"];a=F.analysis(name,self.feats(price=p,atr=p*.01),int(time.time()//3600)*3600-3600,time.time(),[]);e,why=F.enter(s,sym,q,a,time.time());return s,e,why
    def test_loss_and_gain_are_known_in_advance(self):
        for name,(side,stop,take,hours,risk) in F.RULES.items():
            for hit in ("stop","take"):
                s,e,why=self.go(name);self.assertIsNone(why);p=s["positions"]["DEMO-B"];self.assertAlmostEqual(E.equity(s)-1000,-e["fee"]-p["qty"]*(self.svc.quotes["DEMO-B"]["ask"]-self.svc.quotes["DEMO-B"]["bid"])-p["qty"]*p["entry"]*E.SLIP,delta=.2)
                x=p[hit];q={"DEMO-B":dict(bid=x,ask=x,last=x)};es=E.manage(s,q,time.time()+60,"x");self.assertEqual(es[0]["reason"],"Stop loss" if hit=="stop" else "Take profit",name);self.assertTrue(es[0]["fast"])
                self.assertAlmostEqual(es[0]["net"],-risk if hit=="stop" else risk*take,delta=risk*.25);self.assertAlmostEqual(s["cash"]-1000,es[0]["net"],places=6);self.svc.finish(es[0]);self.assertEqual(es[0].get("lesson"),"rapide" if hit=="stop" else None)
    def test_closed_on_time(self):
        for name in F.RULES:
            s,e,_=self.go(name);q={"DEMO-B":self.svc.quotes["DEMO-B"]};self.assertEqual(E.manage(s,q,time.time()+3600*e["hours"]-9,"x"),[]);self.assertEqual(E.manage(s,q,time.time()+3600*e["hours"]+9,"x")[0]["reason"],"Durée maximale")
    def test_scan_trades_on_its_own_and_leaves_room_for_long_trends(self):
        self.svc.prefs["fast"]=True;self.svc.news_at=time.time();old=F.rule;F.rule=lambda f:F.DROP;self.addCleanup(setattr,F,"rule",old);old2=time.time
        S.time.time=lambda:old2()//3600*3600+60;self.addCleanup(setattr,S.time,"time",old2);self.svc.quote_cycle()
        for _ in range(7):self.svc.scan()
        s=self.store.state();self.assertGreaterEqual(len(F.held(s)),5);self.assertEqual(E.slow(s),{});e=self.store.history(1)[0];self.assertIn("rapide à la baisse",e["plain"]);self.svc.quote_cycle();self.svc.snapshot()
        self.assertEqual(s["last_signal"]["DEMO-A:60"],s["positions"]["DEMO-A"]["analysis"]["bar"])
    def test_both_kinds_of_trades_add_up(self):
        import backtest as B
        r=B.together([(0,1000),(86400,1100),(2*86400,1050)],[(80000,1000),(100000,900)]);self.assertAlmostEqual(r["net"],-50);self.assertAlmostEqual(r["drawdown"],.05)
class Flow(Base):
    def trade(self,sym="DEMO-B",frame=240):
        old=E.analyze;E.analyze=lambda *a:self.signal(sym);self.svc.pick=lambda:(sym,frame)
        try:self.svc.scan()
        finally:E.analyze=old
        return self.store.latest(sym,frame)
    def test_entry_and_exit_are_notified_and_counted(self):
        self.sent();a=self.trade();self.assertEqual(a["decision"][:13],"ORDRE EXÉCUTÉ")
        n=self.sent();self.assertEqual(len(n),1);self.assertIn("DEMO-B",n[0]["title"]);self.assertIn("tendance de fond",n[0]["body"])
        s=self.store.state();s["positions"]["DEMO-B"]["take"]=.01;self.store.save(s,[]);self.svc.quote_cycle()
        n=self.sent();self.assertEqual(len(n),1);self.assertIn("objectif",n[0]["body"])
        d=self.svc.statistics();self.assertEqual(d["count"],1);self.assertEqual(d["markets"][0]["name"],"DEMO-B");self.assertAlmostEqual(d["net"],d["total"]-1000,places=6)
    def test_short_frames_never_trade(self):
        old=self.signal
        def short(sym):a=old(sym);a.update(frame=60,choice="Cassure",bar=int(time.time()//3600)*3600-3600);return a
        self.signal=short;a=self.trade(frame=60);self.assertIn("observation seulement",a["decision"]);self.assertEqual(self.store.state()["positions"],{})
    def test_too_late(self):
        old=self.signal
        def late(sym):a=old(sym);a["bar"]-=4*3600+60;return a
        self.signal=late;self.assertIn("Trop tard",self.trade()["decision"])
    def test_an_hour_later_is_fine(self):
        old=self.signal
        def late(sym):a=old(sym);a["bar"]-=3600;return a
        self.signal=late;self.assertIn("ORDRE EXÉCUTÉ",self.trade()["decision"])
    def test_stop_follows_and_cooldown(self):
        self.sent();self.trade();s=self.store.state();p=s["positions"]["DEMO-B"]
        self.assertIsNone(p["take"]);self.assertIsNone(p["expires"]);self.assertIn("Pas de plafond de gain",self.store.history(1)[0]["plain"]);self.assertIn("remonte tout seul",self.sent()[0]["body"])
        q=dict(self.svc.quotes);up=dict(q["DEMO-B"],bid=p["entry"]*1.07,ask=p["entry"]*1.07)
        self.assertEqual(E.manage(s,{"DEMO-B":up},time.time(),"x"),[]);x=p["entry"];b=[[0,x*(1+i/1000),x*(1+i/1000),x*(1+i/1000),x*(1+i/1000),1] for i in range(130)]
        E.trail(p,b);self.assertAlmostEqual(p["stop"],x*(1.129+1.010)/2);E.trail(p,b[:50]);self.assertAlmostEqual(p["stop"],x*(1.129+1.010)/2)
        s=self.store.state();s["positions"]["DEMO-B"]["stop"]=1e9;self.store.save(s,[]);self.svc.quote_cycle()
        self.assertIn("Leçon",self.sent()[0]["body"]);self.assertEqual(len(self.svc.statistics()["lessons"]),1)
        s=self.store.state();s["last_signal"]={};self.store.save(s,[])
        self.assertIn("2 jours : pause",self.trade()["decision"]);self.assertEqual(self.trade("DEMO-C")["decision"][:13],"ORDRE EXÉCUTÉ")
    def test_market_guard(self):
        self.svc.demo=False;day=int(time.time()//86400)*86400;self.svc.regime={day:False};self.svc.regime_at=time.time()
        self.svc.demo=False;self.fake_sources();self.assertIn("Marché global",self.trade()["decision"])
        self.svc.regime={};self.assertIn("pas encore connue",self.trade()["decision"])
        self.svc.regime={day:False};self.svc.set_pref(dict(guard=False));a=self.trade();self.assertIn("EXÉCUTÉ",a["decision"]);self.assertEqual(a["dossier"]["warnings"],1)
        days=[[i*86400,0,0,0,100+i if i<150 else 50,0] for i in range(160)];r=E.regime(days)
        self.assertTrue(r[120*86400]);self.assertFalse(r[155*86400]);self.assertTrue(r[150*86400]);self.assertNotIn(50*86400,r)
    def test_pegged_token_keeps_quotes_but_is_never_bought(self):
        self.trade();self.svc.cat["DEMO-B"]["pegged"]=True;self.svc.quote_cycle();self.assertIn("DEMO-B",self.svc.quotes)
        self.assertNotIn("DEMO-B",self.svc.trend_markets());self.assertEqual(self.trade("DEMO-C")["decision"][:13],"ORDRE EXÉCUTÉ")
    def test_calm_market_is_refused(self):
        rows=[[i*14400,1+i*1e-6,1+i*1e-6+1e-6,1+i*1e-6-1e-6,1+i*1e-6+5e-7,100.] for i in range(260)];rows[-1][2:6]=[1.001,1.0002,1.001,900.]
        a=E.analyze(rows,240,rows[-1][0]+14400);self.assertIsNone(a["choice"]);self.assertIn("trop peu",a["explanation"])
    def test_lessons(self):
        f=lambda **k:S.lesson(**dict(dict(net=-1,frame=240,atr=2,price=100,bar=0,opened=14460,high=101,entry=100,risk=6),**k))
        self.assertEqual([f(net=1),f(atr=.01),f(frame=60),f(opened=20000),f(high=107),f(),f(high=104),f(high=None)],[None,"calme","court","tard","rendu","faux","retour","retour"]);self.assertEqual(f(opened=20000,order="Sell Limit"),"faux")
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
        self.svc.demo=False;self.fake_sources();self.svc.market_up=lambda t:True;self.assertIn("extrême",self.trade()["decision"]);self.svc.demo=True;self.assertEqual(self.store.state()["positions"],{})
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
class Shorts(Base):
    def short(self,sym="DEMO-B",**k):
        q=self.svc.quotes[sym];p=q["last"];self.svc.market_up=lambda t:False
        a=dict(choice=E.SHORT,frame=240,style="x",bar=time.time()-14400-60,features=dict(atr=p*.013,price=p,support=p*1.01,resistance=p*1.2),explanation="x",chart=[],evidence=[],cautions=[]);a.update(setup=None,level=p);a["features"].update(volume_ratio=2,sma50d=p*1.2,support=p*1.0005);a["features"].update(k)
        old=E.analyze;E.analyze=lambda *x:a;self.svc.pick=lambda:(sym,240)
        try:self.svc.scan()
        finally:E.analyze=old
        return self.store.latest(sym,240)
    def close(self,mult):
        s=self.store.state();p=dict(s["positions"]["DEMO-B"]);x=p["entry"]*mult;ev=E.manage(s,{"DEMO-B":dict(bid=x,ask=x,last=x,at=time.time())},time.time(),s["day"]);return p,s,ev
    def test_gains_when_price_falls_and_books_balance(self):
        self.sent();self.assertEqual(self.short()["decision"][:13],"ORDRE EXÉCUTÉ");m=self.sent()[0];self.assertIn("parie à la baisse",m["title"]);self.assertIn("Sell by Market",m["body"])
        s=self.store.state();p=s["positions"]["DEMO-B"];self.assertGreater(p["stop"],p["entry"]);self.assertLessEqual(p["budget"],200.01);self.assertAlmostEqual(E.equity(s),1000,delta=2)
        p,s,ev=self.close(.955);self.assertEqual(ev,[]);self.assertGreater(E.equity(s),1000);s["positions"]["DEMO-B"]["stop"]=p["entry"]*.993
        self.store.save(s,[]);x=p["entry"]*.996;ev=E.manage(s,{"DEMO-B":dict(bid=x,ask=x)},time.time(),s["day"]);self.assertEqual(ev[0]["reason"],"Stop suiveur")
        px=x*1.0005;hand=p["qty"]*(p["entry"]-px)-p["qty"]*(p["entry"]+px)*E.FEE-p["qty"]*p["entry"]*E.BORROW
        self.assertAlmostEqual(ev[0]["net"],hand,places=8);self.assertAlmostEqual(s["cash"],1000+hand,places=8)
    def test_loses_when_price_rises(self):
        self.short();p,s,ev=self.close(1.06);self.assertEqual(ev[0]["reason"],"Stop loss");self.assertLess(ev[0]["net"],0);self.assertIn("lesson",self.svc.finish(ev[0]))
        self.assertIn("pari à la baisse",ev[0]["plain"]);self.store.save(s,ev);self.assertEqual(self.svc.statistics()["modes"][0]["name"],"Paris à la baisse (4 h)")
    def test_margin_call(self):
        self.short();self.assertEqual(self.close(1.9)[1]["positions"],{})  # the 3 % daily limit acts first
        s=self.store.state();s["peak"]=s["day_start"]=1;self.store.save(s,[]);self.assertEqual(self.close(1.9)[2][0]["reason"],"Appel de marge")
    def test_borrowing_cost_grows(self):
        self.short();s=self.store.state();p=s["positions"]["DEMO-B"];p["opened"]-=3*14400;q=dict(bid=p["entry"],ask=p["entry"])
        E.manage(s,{"DEMO-B":q},time.time(),s["day"]);self.assertAlmostEqual(s["positions"]["DEMO-B"]["owed"],p["qty"]*p["entry"]*E.BORROW*4)
    def test_guards(self):
        p=self.svc.quotes["DEMO-B"]["last"]
        self.assertIn("Tendance sur 50 jours",self.short(sma50d=p*.9)["decision"])
        self.svc.cat["DEMO-B"]["shortable"]=False;self.assertIn("Kraken ne permet pas",self.short()["decision"]);self.svc.cat["DEMO-B"]["shortable"]=True
        self.svc.set_pref(dict(shorts=False));self.assertIn("désactivés",self.short()["decision"]);self.svc.set_pref(dict(shorts=True));self.assertEqual(self.short()["decision"][:13],"ORDRE EXÉCUTÉ")
        self.assertIsNotNone(self.svc.snapshot()["positions"][0]["net"])
class RiskAndWatch(Base):
    go=lambda self,*a,**k:Orders.go(self,*a,**k)
    def test_five_dollars_lost_ten_won(self):
        self.addCleanup(setattr,E,"GAIN_USD",None);E.GAIN_USD=10.
        for side in ("long","short"):
            for hit,want in (("stop",-5),("take",10)):
                for atr in (.015,.03,.06):
                    self.assertIn("EXÉCUTÉ",self.go(side,True,atr=atr,gap=.0005)[0]["decision"]);s=self.store.state();p=s["positions"]["DEMO-B"];x=p[hit]
                    ev=E.manage(s,{"DEMO-B":dict(bid=x,ask=x)},p["opened"]+86400,s["day"]);self.assertAlmostEqual(ev[0]["net"],want*(E.SHORT_RISK if side=="short" else 1),delta=.12,msg=(side,hit,atr))
                    s=self.store.state();s.update(positions={},last_signal={},cash=1000.);self.store.save(s,[])
    def test_multiplier_scales_gain_and_loss(self):
        self.addCleanup(setattr,E,"GAIN_USD",None);E.GAIN_USD=10.
        for side in ("long","short"):
            for lev in (1,3,10):
                for hit,want in (("stop",-5*lev),("take",10*lev)):
                    self.svc.set_pref(dict(leverage=lev));a=self.go(side,True,atr=.015,gap=.0005)[0];self.assertIn("EXÉCUTÉ",a["decision"]);s=self.store.state();p=s["positions"]["DEMO-B"];x=p[hit];self.assertAlmostEqual(p["lev"],lev,delta=.02)
                    self.assertAlmostEqual(E.equity(s),1000,delta=3*lev);self.assertLess(p["budget"],220);self.assertAlmostEqual(p["qty"]*p["entry"]/p["margin"],p["lev"])
                    ev=E.manage(s,{"DEMO-B":dict(bid=x,ask=x)},p["opened"]+86400,s["day"]);self.assertEqual(ev[0]["reason"],"Stop loss" if hit=="stop" else "Take profit");self.assertAlmostEqual(ev[0]["net"],want*(E.SHORT_RISK if side=="short" else 1),delta=.03*lev+.1,msg=(side,hit,lev));self.assertAlmostEqual(s["cash"],1000+ev[0]["net"],places=6)
                    if lev>1:self.assertIn("multiplicateur ×"+str(lev),self.store.history(1)[0]["plain"])
                    s=self.store.state();s.update(positions={},last_signal={},cash=1000.,status="run");self.store.save(s,[])
        with self.assertRaises(ValueError):self.svc.set_pref(dict(leverage=50))
    def test_multiplier_is_lowered_on_wild_markets(self):
        self.svc.set_pref(dict(leverage=10));self.go("long",True,atr=.06,gap=.0005);p=self.store.state()["positions"]["DEMO-B"];self.assertAlmostEqual(p["lev"],.6/.18,delta=.01)
        s=self.store.state();x=p["entry"]*.735;s["positions"]["DEMO-B"]["stop"]=0;s["positions"]["DEMO-B"]["trail"]=None;s["positions"]["DEMO-B"]["high"]=p["entry"];ev=E.manage(s,{"DEMO-B":dict(bid=x*1.05,ask=x*1.05)},p["opened"]+60,s["day"]);self.assertEqual(ev,[])
        ev=E.manage(s,{"DEMO-B":dict(bid=x,ask=x)},p["opened"]+60,s["day"]);self.assertEqual(ev[0]["reason"],"Appel de marge")
    def test_card_warns_near_stop(self):
        self.go("long",True,gap=.0005);s=self.store.state();p=s["positions"]["DEMO-B"];p["stop"]=self.svc.quotes["DEMO-B"]["bid"]*.997;p["trail"]=1e9;self.store.save(s,[]);self.svc.quote_cycle();w=self.store.state()["positions"]["DEMO-B"]["watch"]
        self.assertEqual(w["state"],"attention");self.assertIn("stop loss est tout près",w["checks"][-1]["text"])
        self.svc.market_up=lambda t:False;self.svc.prefs["guard"]=False;self.svc.quote_cycle();self.assertIn("contre-courant",str(self.store.state()["positions"]["DEMO-B"]["watch"]))
    def test_atlas_chooses_its_multiplier(self):
        self.assertEqual((E.AUTO,E.leverage(20,.03),E.leverage(20,.06)),((1,1,1,2),20,10));self.addCleanup(setattr,E,"AUTO",E.AUTO);E.AUTO=(1,1,2,3)
        A_=lambda up=True,atr=2,high=True,**k:dict(dict(features=dict(price=100,atr=atr,high60=high),market_up=up),**k);C=lambda a,short=False,cash=1000.:E.choose_leverage(dict(E.fresh(),cash=cash),a,short)[0]
        self.assertEqual([C(A_()),C(A_(False)),C(A_(False,5)),C(A_(None,5,False)),C(A_(False),True),C(A_(penalty=True)),C(A_(),cash=800.)],[3,2,1,1,1,1,1])
        self.svc.set_pref(dict(leverage="auto"));self.go("long",True,atr=.03,gap=.0005);p=self.store.state()["positions"]["DEMO-B"];e=self.store.history(1)[0];self.assertEqual(p["lev"],2);self.assertEqual(p["side"],"long");self.assertIn("multiplicateur ×2 : Bitcoin dans le même sens",e["plain"])
        self.assertIn("multiplicateur ×2",str(p["analysis"]["dossier"]["checks"]));s=self.store.state();E.manage(s,{"DEMO-B":dict(bid=p["stop"],ask=p["stop"])},time.time(),s["day"]);self.assertLess(s["cash"],991)
        self.assertEqual(self.svc.snapshot()["limits"],(.1,.5));self.svc.quote_cycle()
    def test_restart_looks_at_every_market_again(self):
        self.svc.seen={"DEMO-A":(1,1)};self.svc.restart();self.assertEqual(self.svc.seen,{});self.assertEqual(E.MAX_DELAY,4*3600)
    def test_young_market_is_skipped_until_next_candle(self):
        def young(*_):raise ValueError("Historique insuffisant")
        self.svc.queue=[];self.svc.quote_cycle();job=self.svc.pick();self.svc.seen.clear();self.svc.pick=lambda:job;self.svc.feed.bars=young
        self.svc.scan();self.assertGreater(self.svc.seen[job[0]][0],0);self.assertFalse(self.store.state().get("scan_error"))
    def test_backtest_ranks_markets_with_past_volume_only(self):
        self.assertEqual(B.traded([[0,1,1,1,2.,1.],[1,1,1,1,2.,2.],[2,1,1,1,2.,3.]],2),[2.,6.,10.])
    def test_modes(self):
        self.addCleanup(E.set_mode,"prudent");self.assertEqual((E.MAX_POS,E.MAX_SAME_SIDE),(6,4));self.svc.set_pref(dict(mode="agressif"));self.assertEqual((E.MAX_POS,E.TREND_MARKETS,E.MAX_SAME_SIDE),(12,120,10));self.assertEqual(self.svc.snapshot()["max_positions"],12)
        self.assertEqual(S.Service(self.store,M.Demo(),True).prefs["mode"],"agressif")
        with self.assertRaises(ValueError):self.svc.set_pref(dict(mode="fou"))
    def test_daily_limit_lifts_next_day_total_does_not(self):
        for peak,lock,after in ((1000,"jour","run"),(1200,"total","locked")):
            s=E.fresh();s.update(cash=965.,day="a",day_start=1000.,peak=float(peak));E.manage(s,{},0,"a");self.assertEqual((s["status"],s["lock"]),("locked",lock));E.manage(s,{},0,"b");self.assertEqual(s["status"],after)
    def test_stake_is_capped(self):
        self.addCleanup(setattr,E,"FEE_SHARE",E.FEE_SHARE);E.FEE_SHARE=1;self.go("long",True,atr=.006,gap=.0005);p=self.store.state()["positions"]["DEMO-B"];self.assertLessEqual(p["budget"],200.01);self.assertGreater(p["budget"],190)
    def exits(self):
        self.svc.quote_cycle();return self.store.history(1)[0]
    def test_leaves_when_market_turns(self):
        self.go("long",True,gap=.0005);self.svc.quote_cycle();self.assertEqual(self.store.state()["positions"]["DEMO-B"]["watch"]["state"],"ok")
        self.svc.market_up=lambda t:False;e=self.exits();self.assertEqual(e["reason"],"Sortie anticipée");self.assertIn("sous sa moyenne",e["plain"]);self.assertEqual(self.store.state()["positions"],{})
    def test_leaves_on_shock_and_empty_book(self):
        self.assertTrue(E.shock([0,100,0,0,93],2,False));self.assertFalse(E.shock([0,100,0,0,95],2,True));self.assertFalse(E.shock([0,100,0,0,97],2,False))
        self.go("long",True,gap=.0005);self.svc.health["DEMO-B"]=dict(shock=time.time()+1);self.assertIn("grosse bougie",self.exits()["plain"])
        s=self.store.state();s["last_signal"]={};self.store.save(s,[]);self.store.db.execute("DELETE FROM events");self.svc.health={}
        self.go("long",True,gap=.0005);self.svc.feed.depth=lambda x:[10,10];self.svc.health={};self.svc.watch_books();self.svc.quote_cycle();self.assertEqual(self.store.state()["positions"]["DEMO-B"]["watch"]["state"],"attention")
        self.svc.health["DEMO-B"]["at"]=0;self.svc.watch_books();self.assertIn("presque plus personne",self.exits()["plain"])
    def test_leaves_on_bad_news_only_when_against_us(self):
        for side,titles,gone in (("long",["Bitcoin hacked"],0),("long",["DEMO-B token exploited, hackers drain funds"],1),("short",["DEMO-B token exploited, hackers drain funds"],0),("short",["DEMO-B surges to record high","DEMO-B wins approval, price soars"],1)):
            self.go(side,True,gap=.0005);self.assertIn("DEMO-B",self.store.state()["positions"]);self.svc.demo=False;self.svc.cat_at=time.time()
            self.svc.items=items(titles,"crypto")+items(QUIET,"monde");self.svc.world=N.climate(self.svc.items,[],NOW);self.svc.news_at=time.time();self.svc.cat["DEMO-B"]["category"]="Crypto"
            self.svc.quote_cycle();self.assertEqual("DEMO-B" not in self.store.state()["positions"],bool(gone),titles)
            self.svc.demo=True;self.svc.items=[];s=self.store.state();s.update(positions={},last_signal={},cash=1000.);self.store.save(s,[]);self.store.db.execute("DELETE FROM events")
class Orders(Base):
    def go(self,side="long",choice=True,atr=.013,gap=.01,**prefs):
        """A signal whose level is `gap` away from the price."""
        sym="DEMO-B";p=self.svc.quotes[sym]["last"];sh=side=="short";d=-1 if sh else 1;self.svc.market_up=lambda t:not sh
        k=E.SHORT if sh else E.TREND;lv=p*(1-d*gap) if choice else p*(1+d*gap)
        a=dict(choice=k if choice else None,setup=None if choice else k,level=lv,frame=240,style="x",bar=time.time()-14400-60,explanation="x",chart=[],evidence=[],cautions=[],features=dict(atr=p*atr,price=p,rsi=55,volume_ratio=1.5,support=lv if sh else p*.9,resistance=p*1.1 if sh else lv,sma50d=p*(1.2 if sh else .8)))
        old=E.analyze;E.analyze=lambda *x:a;self.svc.pick=lambda:(sym,240)
        try:self.svc.scan()
        finally:E.analyze=old
        return self.store.latest(sym,240),p,lv
    def tick(self,x,now=None):
        s=self.store.state();q=dict(self.svc.quotes);q["DEMO-B"]=dict(bid=x*.9999,ask=x*1.0001,last=x,volume=1,at=time.time());c=self.svc.cat
        ev=E.work_orders(s,q,now or time.time(),lambda k:(0,8,0),self.svc.recheck);self.store.save(s,[self.svc.finish(e) for e in ev]);return s,ev
    def test_all_six_waiting_orders_and_market(self):
        for side,choice,atr,name in (("long",1,.013,"Buy Limit"),("short",1,.013,"Sell Limit"),("long",0,.013,"Buy Stop"),("short",0,.013,"Sell Stop"),("long",0,.03,"Buy Stop Limit"),("short",0,.03,"Sell Stop Limit")):
            a,p,lv=self.go(side,bool(choice),atr);self.assertEqual(a["decision"],"ORDRE PLACÉ · "+name)
            o=self.store.state()["orders"]["DEMO-B"];d=1 if side=="long" else -1;self.assertIsNone(o["take"]);self.assertLess(d*(o["stop"]-o["level"]),0)
            s,ev=self.tick(p);self.assertEqual(ev,[]);self.assertEqual(s["cash"],1000)
            s,ev=self.tick(o["level"]*(1+(d if not choice else -d)*.0005));self.assertEqual(ev[0]["type"],"ACHAT",name);self.assertEqual(ev[0]["order"],name)
            pos=s["positions"].pop("DEMO-B");self.assertEqual(pos["side"],side);self.assertEqual(s["orders"],{});s.update(cash=1000,last_signal={});self.store.save(s,[])
        for side,name in (("long","Buy by Market"),("short","Sell by Market")):
            self.assertEqual(self.go(side,True,gap=.0008)[0]["decision"],"ORDRE EXÉCUTÉ · "+name);s=self.store.state();s["positions"]={};s["last_signal"]={};self.store.save(s,[])
    def test_stop_limit_refuses_a_bad_price_then_accepts(self):
        a,p,lv=self.go("long",False,.03);o=self.store.state()["orders"]["DEMO-B"]
        self.assertEqual(self.tick(o["limit"]*1.02)[1],[]);self.assertTrue(self.store.state()["orders"]["DEMO-B"]["triggered"])
        ev=self.tick(o["limit"]*.999)[1];self.assertEqual(ev[0]["type"],"ACHAT");self.assertLessEqual(ev[0]["price"],o["limit"])
    def test_expiry_cancel_and_recheck(self):
        self.go();o=self.store.state()["orders"]["DEMO-B"];ev=self.tick(o["level"]*1.01,o["until"]+1)[1];self.assertEqual(ev[0]["type"],"ANNULÉ");self.assertIn("délai",ev[0]["plain"])
        self.go();self.svc.cancel_order("DEMO-B");self.assertEqual(self.store.state()["orders"],{})
        with self.assertRaises(ValueError):self.svc.cancel_order("DEMO-B")
        self.go();self.svc.set_pref(dict(symbol="DEMO-B",list="blacklist"));ev=self.tick(o["level"]*.999)[1];self.assertIn("liste noire",ev[0]["reason"]);self.assertEqual(self.store.state()["positions"],{})
    def test_file_must_be_complete(self):
        self.svc.demo=False;self.fake_sources();self.svc.refresh_regime=lambda:None
        def why():
            s=self.store.state();s["orders"]={};self.store.save(s,[]);return self.go()[0]
        a=why();self.assertEqual(a["decision"],"ORDRE PLACÉ · Buy Limit");self.assertEqual(len(a["dossier"]["checks"]),11)
        src=self.svc.sources;src.value="fiche absente";self.assertIn("Fiche du projet",why()["decision"]);src.value=None
        src.project=lambda b,p:None;self.assertIn("trop petit",why()["decision"]);del src.project
        src.fear=dict(value=50,at=0);self.assertIn("Humeur",why()["decision"]);src.fear=dict(value=50,at=time.time())
        self.svc.news_at=0;self.assertIn("Actualité",why()["decision"]);self.svc.news_at=time.time()
        self.svc.feed.depth=lambda s:[10,10];self.assertIn("Liquidité",why()["decision"])
        def boom(s):raise RuntimeError("x")
        self.svc.feed.depth=boom;self.assertIn("Carnet",why()["decision"]);self.assertEqual(self.store.state()["positions"],{})
    def test_project_sheet(self):
        self.store.put("coins",dict(at=time.time(),list=dict(ABC=dict(id="abc",name="Abc",current_price=2.0,market_cap=1e9))));self.store.put("projects",dict(abc=dict(at=time.time(),born=None,categories=[],text="")))
        s=S.D.Sources(self.store);self.assertEqual(s.project("ABC",2.1)["name"],"Abc");self.assertIsInstance(s.project("ABC",9),str);self.assertIsNone(s.project("ZZZ",1))
        s.coins={};self.assertIsInstance(s.project("ABC",2),str)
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
            c=c.split(";")[0];self.assertEqual(call("/api/state",cookie=c)[0],200);self.assertIn(b'id="total"',call("/",cookie=c)[1])
            self.assertEqual(call("/api/state",cookie=c[:-2]+"zz")[0],401);self.assertFalse(S.Gate(self.store,"autre-mot-de-passe").valid(c))
            for _ in range(9):call("/api/login",{"password":"faux"})
            self.assertIn("5 minutes",call("/api/login",{"password":"un-vrai-mot-de-passe"})[1].decode())
        finally:srv.shutdown();srv.server_close()
class FeesAndRestart(Base):
    def test_calm_markets_are_refused(self):
        self.addCleanup(setattr,E,"FEE",E.FEE);E.FEE=.004
        a=Orders.go(self,"long",True,atr=.007,gap=.0005)[0];self.assertIn("PAS D'ORDRE · Frais",a["decision"])
        self.assertAlmostEqual(E.fee_share(.01,False,.001),.01/.04)
    def test_restart(self):
        Orders.go(self,"long",True,gap=.0005);self.svc.set_pref(dict(symbol="DEMO-C",list="favorites"));self.svc.quote_cycle();s=self.store.state();s["status"]="locked";s["cash"]=500.;self.store.save(s,[])
        self.svc.control("restart");s=self.store.state();self.assertEqual([s["cash"],s["positions"],s["orders"],s["status"],E.equity(s)],[1000.,{},{},"run",1000.])
        self.assertEqual([e["type"] for e in self.store.history()],["SYSTÈME"]);self.assertEqual(self.svc.prefs["favorites"],["DEMO-C"]);self.assertEqual(self.store.closed(),[])
        kept=[r[0] for r in self.store.db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'events_%'")];self.assertEqual(self.store.db.execute(f"SELECT count(*) FROM {kept[0]}").fetchone()[0],1)
        self.svc.quote_cycle();self.assertEqual(self.svc.statistics()["count"],0)
class Ai(Base):
    def reply(self,out,**kw):return dict(dict(content=[dict(type="thinking",thinking="x"),dict(type="text",text=json.dumps(out))],stop_reason="end_turn",usage=dict(input_tokens=1000,output_tokens=1000)),**kw)
    def setUp(self):
        super().setUp();self.an=A.Analyst(self.store,"test");self.sent_=[]
    def plug(self,answer):
        def post(body):
            self.sent_.append(body);x=answer(body) if callable(answer) else answer
            if isinstance(x,Exception):raise x
            return x
        self.an.post=post
    def test_reads_and_bounds(self):
        its=items(["Bitcoin wallet firm hacked","Solana network halted after exploit"],"crypto");self.plug(self.reply(dict(articles=[dict(numero=0,actifs=[dict(symbole="btc",impact=-1),dict(symbole="<b>",impact=3)],crypto=-9,tension=7,resume="Une  société est piratée."),dict(numero=9,actifs=[],crypto=0,tension=0,resume=""),dict(numero=1,actifs=[dict(symbole="SOL",impact="x")],crypto=0,tension=0,resume="")])))
        r=self.an.read(its,NOW);self.assertEqual(list(r.values()),[dict(assets={"BTC":-1},crypto=-3,tension=3,resume="Une société est piratée.")])
        self.assertEqual(self.sent_[0]["output_config"]["format"]["type"],"json_schema");self.assertAlmostEqual(self.an.usage()["usd"],.0006)
        done=[N.apply(i,r[i["id"]]) if i["id"] in r else i for i in its];self.assertEqual(len([i for i in done if "ai" not in i]),1)
    def test_understanding_beats_keywords(self):
        ai=lambda a,c=0,t=0:dict(assets=a,crypto=c,tension=t,resume="Résumé.")
        one=lambda title,x,kind="crypto":N.apply(items([title],kind)[0],x)
        quiet=items(QUIET,"monde");V=lambda its,b="SOL":N.assess(its+quiet,N.climate(its+quiet,[],NOW),b,"Crypto",NOW)
        self.assertTrue(V(items(["Solana wallet hacked, says firm"],"crypto"))["own_block"]);self.assertFalse(V([one("Solana wallet hacked, says firm",ai({"SOL":-1}))])["own_block"])
        v=V([one("Validators stop producing blocks",ai({"SOL":-3}))]);self.assertTrue(v["own_block"]);self.assertEqual(v["titles"][0]["resume"],"Résumé.")
        self.assertEqual(N.climate([one("War museum opens",ai({},0,0),"monde") for _ in range(6)],[],NOW)["tension"],0)
    def test_errors_never_open_the_door(self):
        self.plug(urllib.error.HTTPError("u",401,"no",{},io.BytesIO(b"{}")));self.assertEqual(self.an.read(items(["x hacked"],"crypto"),NOW),{});self.assertIn("Clé refusée",self.an.error)
        n=len(self.sent_);self.an.read(items(["y"],"crypto"),NOW);self.assertEqual(len(self.sent_),n)
        self.an.retry=0;self.plug(self.reply({},stop_reason="max_tokens"));self.assertIsNone(self.an.opinion("k","f"))
        self.an.retry=0;u=self.an.usage();u["usd"]=9;self.store.put("analyst",u);self.assertIsNone(self.an.opinion("k","f"));self.assertIn("Budget",self.an.error)
        self.assertFalse(A.Analyst(self.store,"").on)
    def test_opinion_can_block_a_trade(self):
        self.svc.analyst=self.an;self.svc.demo=False;self.fake_sources();self.svc.refresh_regime=lambda:None
        for avis,want in (("bloque","PAS D'ORDRE · Avis de l'analyste IA : Vote décisif demain"),("ok","ORDRE PLACÉ · Buy Limit")):
            self.an.cache.clear();self.plug(self.reply(dict(avis=avis,raison="Vote décisif demain.")));a=Orders.go(self)[0];self.assertIn(want,a["decision"]);self.assertIn("Sens : achat",self.sent_[-1]["messages"][0]["content"])
        self.assertEqual(len(a["dossier"]["checks"]),12)
    def test_readings_survive_the_next_download(self):
        self.svc.analyst=self.an;self.plug(lambda b:self.reply(dict(articles=[dict(numero=k,actifs=[],crypto=0,tension=1,resume="Vu.") for k in range(25)])))
        old=N.download;N.download=lambda u:feed(QUIET)
        try:self.svc.news_cycle();n=len(self.sent_);self.svc.news_cycle()
        finally:N.download=old
        self.assertGreater(n,0);self.assertEqual(len(self.sent_),n);self.assertTrue(all(i["ai"]["resume"]=="Vu." for i in self.svc.items));self.assertEqual(self.svc.headlines()["items"][0]["resume"],"Vu.")
class Past(unittest.TestCase):
    def flat(self,extra,n=320):
        """A calm rise, then the candles under test."""
        b=[];p=100.
        for i in range(n):b.append([i*14400,p,p*1.01,p*.99,p*1.0005,100.]);p*=1.0005
        return b+[[(n+k)*14400,*row] for k,row in enumerate(extra)]
    def play(self,extra,**kw):
        b=self.flat(extra);p=b[319][4];return B.run(dict(X=dict(bars=b,signals=B.signals(b),spread=0,shortable=True,volume=1)),lambda t:True,0,**kw)
    def test_win_loss_and_harsh_order(self):
        top=max(r[2] for r in self.flat([])[-20:]);go=[top*.99,top*1.0301,top*.99,top*1.03,300.]
        back=lambda h,l:[top*1.03,h,l,top*1.02,100.]
        for name,extra,want in (("gain",[go,back(top*1.031,top*.999),[top*1.02,top*1.3,top*1.0,top*1.25,100.]],10),("perte",[go,back(top*1.031,top*.999),[top*1.02,top*1.02,top*.8,top*.85,100.]],-5),
                ("les deux dans la même bougie : la perte d'abord",[go,back(top*1.031,top*.999),[top*1.02,top*1.3,top*.8,top*1.1,100.]],-5)):
            r=self.play(extra,GAIN_USD=10.);self.assertEqual(len(r["sold"]),1,name);self.assertTrue(abs(r["sold"][0]["net"]-want)<.15 or want<0 and -5.1<r["sold"][0]["net"]<0,(name,r["sold"][0]["net"]))
    def test_no_future_and_hours(self):
        b=self.flat([[120,130,119,129,900.]]);a=B.signals(b);b[-1][4]=1e-3;c=B.signals(b[:-1]);self.assertEqual({k:v["choice"] for k,v in a.items() if k<320},{k:v["choice"] for k,v in c.items()})
        g=B.group([(0,1,2,.5,1.5,10),(3600,1.5,3,1,2,10),(14400*3,2,2,2,2,1)],14400*5);self.assertEqual(g[0],[0,1,3,.5,2,20]);self.assertEqual([x[0] for x in g],[0,14400,28800,43200]);self.assertEqual(g[1][5],0)
        self.assertEqual(len(B.group([(0,1,2,.5,1.5,10)],7200)),0)
    def test_order_expiring_while_another_market_plays(self):
        """Many markets, aggressive mode: an order may vanish before its own turn."""
        import random
        def walk(seed,n=1200):
            r=random.Random(seed);p=100.;o=[]
            for i in range(n):q=p*math.exp(r.gauss(0,.018));o.append([i*14400,p,max(p,q)*1.006,min(p,q)*.994,q,r.uniform(50,200)]);p=q
            return o
        mk={}
        for k in range(15):b=walk(k);mk[str(k)]=dict(bars=b,signals=B.signals(b),spread=.001,shortable=True,volume=k)
        for mode in E.MODES:r=B.run(mk,lambda t:(t//(86400*40))%2==0,0,guard=False,lev=5,**E.MODES[mode]);self.assertGreater(len(r["sold"]),20)
        self.assertEqual(E.MAX_POS,6)
    def test_whole_job(self):
        with tempfile.TemporaryDirectory() as d:
            now=int(time.time())//14400*14400;calls=[]
            def get(self_,url):
                calls.append(url);base=url.split("/products/")[1].split("-")[0]
                if base=="NOPE":return None
                a,b=[calendar.timegm(time.strptime(url.split(k)[1][:20],"%Y-%m-%dT%H:%M:%SZ")) for k in ("start=","end=")]
                f=lambda t:100*math.exp(.15*math.sin(t/9e5)+.03*math.sin(t/5e4));return [[t,min(f(t),f(t+3600))*.997,max(f(t),f(t+3600))*1.003,f(t),f(t+3600),50+40*math.sin(t/3e4)] for t in range(a,b+1,3600)][::-1]
            f=lambda t:100*math.exp(.15*math.sin(t/9e5)+.03*math.sin(t/5e4));mk=lambda s:dict(symbol=s,base=s,name=s,price=f(now),spread=.001,volume=5,shortable=True)
            p=pathlib.Path(d);(p/"j").write_text(json.dumps(dict(cache=str(p/"c"),days=150,markets=[mk("BTC"),mk("NOPE"),dict(mk("OTHER"),price=5)])))
            old=B.Prices.get;B.Prices.get=get
            try:
                B.main(str(p/"j"),str(p/"o"));n=len(calls);B.main(str(p/"j"),str(p/"o"))
            finally:B.Prices.get=old
            r=json.loads((p/"o").read_text());self.assertEqual([r["markets"],r["skipped"]],[1,["NOPE","OTHER"]]);self.assertEqual(len(r["variants"]),len(B.VARIANTS)+1);self.assertGreater(r["variants"][0]["count"],0);self.assertLess(len(calls)-n,n/2)
            self.assertIsNone(E.GAIN_USD)
if __name__=="__main__":unittest.main(verbosity=1)
