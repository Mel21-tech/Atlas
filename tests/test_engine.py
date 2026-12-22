import sys,pathlib,unittest,time,tempfile,math
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import engine as E
from market import Demo,validate
from server import Store,Service,research_csv
class EngineTest(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        self.s=E.fresh()
        self.q={"bid":99.95,"ask":100.00,"at":self.now}
        self.a={"choice":"Tendance","frame":15,"style":"Intraday","bar":int(self.now//900)*900-900,
                "features":{"atr":1.0,"price":100},"explanation":"Signal testé","chart":[]}
    def buy(self):
        event,why=E.enter(self.s,"A",self.q,self.a,self.now)
        self.assertIsNotNone(event,why);return event
    def test_accounting_stop(self):
        e=self.buy();self.assertLess(self.s["cash"],1000);p=self.s["positions"]["A"]
        self.assertLessEqual(p["budget"],100)
        got=E.manage(self.s,{"A":{"bid":p["stop"]-.2}},self.now+1,"2026-12-22")
        if not got:
            self.fail("Stop non déclenché")
        self.assertEqual(got[0]["reason"],"Stop loss");self.assertFalse(self.s["positions"])
        self.assertLess(got[0]["net"],0); self.assertAlmostEqual(self.s["cash"],1000+got[0]["net"])
        self.assertGreater(self.s["fees"],e["fee"])
        other,reason=E.enter(self.s,"A",self.q,self.a,self.now+1)
        self.assertIsNone(other)
    def test_take(self):
        self.buy();p=self.s["positions"]["A"];out=E.manage(self.s,{"A":{"bid":p["take"]+.1}},self.now+10,"2026-12-22")
        self.assertEqual(out[0]["reason"],"Take profit");self.assertGreater(out[0]["net"],0)
    def test_pause_keeps_risk(self):
        self.buy();self.s["status"]="pause";p=self.s["positions"]["A"]
        self.assertIsNone(E.enter(self.s,"B",self.q,self.a,self.now)[0])
        out=E.manage(self.s,{"A":{"bid":p["stop"]-.1}},self.now+10,"2026-12-22");self.assertEqual(out[0]["type"],"VENTE")
    def test_trailing(self):
        self.buy();p=self.s["positions"]["A"];orig=p["stop"]
        E.manage(self.s,{"A":{"bid":p["entry"]+p["risk"]*1.6}},self.now+10,"2026-12-22")
        self.assertGreater(p["stop"],orig)
        out=E.manage(self.s,{"A":{"bid":p["stop"]-.05}},self.now+11,"2026-12-22")
        self.assertEqual(out[0]["reason"],"Stop suiveur")
    def test_no_fake_fill(self):
        self.buy();self.s["status"]="closing"
        self.assertEqual(E.manage(self.s,{},self.now+1,"2026-12-22"),[])
        self.assertIn("A",self.s["positions"])
        self.assertEqual(E.manage(self.s,{"A":{"bid":99}},self.now+2,"2026-12-22")[0]["type"],"VENTE")
        self.assertEqual(self.s["status"],"stop")
    def test_guards(self):
        for q,a in [({"bid":90,"ask":100},self.a),(self.q,dict(self.a,choice=None)),(self.q,dict(self.a,bar=1)),(self.q,dict(self.a,bar=self.now))]:
            self.assertIsNone(E.enter(self.s,"A",q,a,self.now)[0])
        self.assertIsNone(E.enter(self.s,"A",self.q,self.a,self.now,minimum=1000)[0])
    def test_model_and_validation(self):
        b=Demo().bars("DEMO-A",15);a=E.analyze(b,15,self.now);self.assertEqual(len(a["models"]),3)
        self.assertIn(a["features"]["regime"],["Haussier","Baissier","Latéral"])
        self.assertEqual(len(a["chart"]),120)
        b[50][0]+=1
        with self.assertRaises(ValueError):validate(b,15)
    def test_store_restart(self):
        e=self.buy()
        with tempfile.TemporaryDirectory() as t:
            path=pathlib.Path(t)/"test.sqlite";store=Store(path);store.save(self.s,[e]);store.db.close()
            store=Store(path);self.assertEqual(store.state(),self.s);self.assertEqual(store.history()[0]["type"],"ACHAT")
            self.assertEqual(store.event(1)["analysis"]["choice"],"Tendance")
            store.db.close()
    def test_service_cycle(self):
        with tempfile.TemporaryDirectory() as t:
            store=Store(pathlib.Path(t)/"d.sqlite");svc=Service(store,Demo(),True)
            svc.quote_cycle();svc.scan();out=svc.snapshot()
            self.assertEqual(len(out["markets"]),6);self.assertTrue(out["demo"]);self.assertEqual(out["scanned"],1)
            svc.control("pause");self.assertEqual(store.state()["status"],"pause")
            svc.control("resume");svc.control("stop");self.assertEqual(store.state()["status"],"stop")
            store.db.close()
    def test_six_positions_and_exposure(self):
        for i in range(7):
            e,why=E.enter(self.s,"S%d"%i,self.q,dict(self.a),self.now)
            self.assertEqual(e is not None,i<6,why)
        invested=sum(p["budget"] for p in self.s["positions"].values())
        self.assertLessEqual(invested,600.01);self.assertGreater(invested,550)
    def test_news_factor_only_shrinks(self):
        other=E.fresh();full=E.enter(self.s,"A",self.q,dict(self.a),self.now)[0]["budget"]
        half=E.enter(other,"A",self.q,dict(self.a),self.now,factor=.5)[0]["budget"];self.assertAlmostEqual(half,full/2,delta=.01)
        third=E.fresh();self.assertAlmostEqual(E.enter(third,"A",self.q,dict(self.a),self.now,factor=9)[0]["budget"],full)
if __name__=="__main__":unittest.main(verbosity=2)
