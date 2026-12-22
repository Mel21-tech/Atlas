from unittest import TestCase
from unittest.mock import Mock,patch
from types import SimpleNamespace as N
from app.market import Query,snapshot,check,kraken
from app.main import app
from fastapi.testclient import TestClient

class Market(TestCase):
    def setUp(self):
        self.q=Query(venue='MT5',symbol='EURUSD',minutes=60)
        self.mt=Mock(ACCOUNT_TRADE_MODE_DEMO=0,TIMEFRAME_H1=60)
        self.mt.account_info.return_value=N(trade_mode=0,login=1,server='demo',balance=50,equity=50,currency='EUR')
    def test_refuse_real(self):
        self.mt.account_info.return_value.trade_mode=2
        with self.assertRaises(ValueError):snapshot(self.q,self.mt)
        self.mt.copy_rates_from_pos.assert_not_called()
    def test_demo(self):
        self.mt.copy_rates_from_pos.return_value=[dict(time=i,open=2,high=3,low=1,close=2,tick_volume=100) for i in range(1,151)]
        self.mt.positions_get.return_value=self.mt.history_deals_get.return_value=[]
        self.assertEqual(len(snapshot(self.q,self.mt)['rows']),150)
        self.mt.copy_rates_from_pos.assert_called_once_with('EURUSD',60,1,700)
    def test_auth(self):
        self.assertEqual(TestClient(app).post('/api/market',json=self.q.model_dump()).status_code,401)
    @patch('app.market.httpx.get')
    def test_last_open(self,get):
        get.return_value.json.return_value=dict(error=[],result={'pair':[[i,2,3,1,2,2,100] for i in range(1,152)]})
        self.assertEqual(kraken(Query(venue='Kraken',symbol='XBTUSD',minutes=60))['rows'][-1][0],150)
    def test_bad_rows(self):
        with self.assertRaises(ValueError):check([[1,2,3,1,2,1]]*130)
