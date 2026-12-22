import os,json,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from app import analysis as a,watch
from app.main import app

phrase='Inflation expectations remain uncertain because the historical sample is limited'
text=phrase+' and further evidence will be needed to compare the results across markets and periods.'
def output(cards):
    return json.dumps(dict(resume='Échantillon limité',extrait=phrase,limite='Période inconnue',confiance='modérée',
                           comparaisons=[dict(fiche=c['id'],relation='incomparable',motif='Périmètre distinct') for c in cards]))

class Analysis(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj in [patch.object(watch,'DATA',Path(tmp.name)),patch.dict(os.environ,ATLAS_TOKEN='test',AUTO_ANALYSE='1',OPENAI_API_KEY='fake',OPENAI_MODEL='fake',AI_DAY='3',AI_MONTH='60'),patch.object(a.time,'sleep')]:
            obj.start()
            self.addCleanup(obj.stop)
        self.doc=dict(source=next(iter(watch.FEEDS)),url='https://www.ecb.europa.eu/example.pdf',summary=text)
        with watch.db() as c:
            c.execute("INSERT INTO docs(source,url,title,summary,digest) VALUES(?,?,'Inflation',?,'test')",tuple(self.doc.values()))
    def test_isolation(self):
        with patch.object(a,'request',side_effect=lambda t,c,m:output(c)) as f:
            a.run()
            a.run()
            self.assertEqual(f.call_count,1)
        with TestClient(app,headers={'X-Atlas-Token':'test'}) as c:
            d=c.post('/api/watch',json={}).json()
            self.assertEqual(d['quota']['day'],1)
            self.assertEqual(d['items'][0]['analysis']['draft']['confiance'],'faible')
            self.assertEqual(d['items'][0]['state'],'pending')
            self.assertFalse(watch.reviewed('Inflation'))
            self.assertEqual(c.post('/api/retry',json={'id':1}).status_code,409)
    def test_invented_quote(self):
        with self.assertRaises(ValueError):
            a.validate(output([]),'absent',[],'HTML')
    def test_invalid_ref(self):
        with self.assertRaises(ValueError):
            a.validate(output([{'id':'K99'}]),text,[],'HTML')
    def test_budget(self):
        with patch.dict(os.environ,AI_MONTH='1'):
            self.assertTrue(a.reserve('question'))
            self.assertFalse(a.reserve('other'))
    def test_disabled(self):
        with patch.dict(os.environ,AUTO_ANALYSE='0'),patch.object(a,'request') as f:
            a.run()
            f.assert_not_called()
    def test_parser(self):
        parser=a.Reader()
        parser.feed('<nav><p>ignore</p></nav><p>ab<b>cd</b><script>hidden</script></p>')
        self.assertEqual(''.join(parser.parts).strip(),'abcd')
    def test_wrong_host(self):
        with self.assertRaises(ValueError):
            a.read(dict(self.doc,url='https://example.net/page'))
    def test_invalid_response(self):
        with patch.object(a,'request',return_value='not JSON'):
            a.run()
        with TestClient(app,headers={'X-Atlas-Token':'test'}) as c:
            data=c.post('/api/watch',json={}).json()
            self.assertNotIn('draft',data['items'][0]['analysis'])
            self.assertEqual(c.post('/api/retry',json={'id':1}).status_code,200)
    def test_short(self):
        with patch.object(a,'read',return_value=('RSS','short')),patch.object(a,'request') as f:
            a.run()
            f.assert_not_called()
