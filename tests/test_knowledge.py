import os, unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.knowledge import search, cards, sources
class Research(unittest.TestCase):
    def test_links(self):
        self.assertEqual(len(cards),len({c['id'] for c in cards}))
        self.assertEqual(set(sources),{n for c in cards for n in c['refs']})
    def test_search(self):
        for q,k in [('FVG','K23'),('order_check','K05'),('historique transactions MT5','K06'),('theta','K15'),('révisions ALFRED','K07'),('stop loss','K17'),('PSCA','K14'),('order block','K24'),('surapprentissage','K10'),('momentum','K21')]:
            self.assertEqual(search(q)[0]['id'],k,q)
        self.assertFalse(search('bananes oranges'))
    @patch.dict(os.environ,ATLAS_TOKEN="demo",OPENAI_API_KEY="")
    def test_access(self):
        with TestClient(app) as c:
            for endpoint in ['/api/knowledge','/api/ask']:
                self.assertEqual(c.post(endpoint,json=dict(question="FVG")).status_code,401)
                result=c.post(endpoint,headers={'X-Atlas-Token':'demo'},json=dict(question="FVG"))
                self.assertIn('Hypothèse',result.json()['answer'])
