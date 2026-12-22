import os,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import watch
from app.main import app

def feed(url):
    return b'<rss><channel><item><title>Inflation and rates</title><link>/example?utm_source=x</link><description>First</description></item></channel></rss>'

class Watch(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj in [patch.object(watch,'DATA',Path(tmp.name)),patch.dict(os.environ,ATLAS_TOKEN='test',WATCH_HOUR_UTC='6',OPENAI_API_KEY='')]:
            obj.start()
            self.addCleanup(obj.stop)
    def test_schedule(self):
        t=datetime(2026,1,1,6,tzinfo=timezone.utc)
        self.assertFalse(watch.due(t.replace(hour=5)))
        self.assertTrue(watch.due(t))
        self.assertFalse(watch.due(t))
        self.assertTrue(watch.due(t.replace(day=2)))
    def test_atom(self):
        r=watch.parse(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title><link href="/a"/></entry></feed>',next(iter(watch.FEEDS.values())))
        self.assertEqual(len(r),1)
    def test_reject(self):
        for body in [b'<!DOCTYPE foo><rss/>',feed('').replace(b'/example',b'https://example.org/a'),b'<html/>',b'a'*3000001]:
            with self.assertRaises(ValueError):
                watch.parse(body,next(iter(watch.FEEDS.values())))
    def test_outage(self):
        watch.collect(lambda url: b'<html/>' if 'ecb' in url else feed(url))
        b=watch.board('pending','',0)
        self.assertEqual(len(b['items']),1)
        self.assertEqual(sum(r['result'].startswith('Échec') for r in b['runs']),2)
    def test_access(self):
        with TestClient(app) as c:
            for endpoint in ['/api/watch','/api/review']:
                self.assertEqual(c.post(endpoint,json={}).status_code,401)
    def test_cycle(self):
        watch.collect(feed)
        watch.collect(lambda u:feed(u).replace(b'?utm_source=x',b''))
        with TestClient(app,headers={'X-Atlas-Token':'test'}) as c:
            docs=c.post('/api/watch',json={}).json()['items']
            self.assertEqual(len(docs),2)
            self.assertTrue(docs[0]['related'])
            item=docs[0]['id']
            def ask():
                return c.post('/api/ask',json={'question':'exempleunique'}).json()['answer']
            data=dict(id=item,state='accepted')
            self.assertEqual(c.post('/api/review',json=data).status_code,400)
            self.assertNotIn('Note relue',ask())
            data['note']='exempleunique : note fictive, portée limitée'
            self.assertEqual(c.post('/api/review',json=data).status_code,200)
            self.assertIn('Note relue',ask())
            watch.collect(lambda u:feed(u).replace(b'First',b'Second'))
            self.assertNotIn('Note relue',ask())
            self.assertTrue(watch.board('pending','Second',0)['items'][0]['previous'])
