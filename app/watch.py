"""Veille RSS/Atom. Aucune clé d'IA ni accès courtier."""
import sqlite3, os, re, hashlib, json, time, sys, html
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit, parse_qsl, urlencode, urljoin
from urllib.request import build_opener, HTTPRedirectHandler, Request
from xml.etree import ElementTree as ET
from contextlib import contextmanager, closing
from .knowledge import search,words

FEEDS={
 'BCE • Actualités':'https://www.ecb.europa.eu/rss/press.html',
 'BCE • Recherche':'https://www.ecb.europa.eu/rss/wppub.html',
 'Fed • Politique monétaire':'https://www.federalreserve.gov/feeds/press_monetary.xml',
 'Fed • Recherche':'https://www.federalreserve.gov/feeds/working_papers.xml'}
DATA=Path('/data') if Path('/data').exists() else Path(__file__).resolve().parents[1]/'data'
def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

@contextmanager
def db():
    DATA.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DATA/'watch.sqlite',timeout=15)) as c:
        c.row_factory=sqlite3.Row
        c.executescript("""
        CREATE TABLE IF NOT EXISTS docs(
          id INTEGER PRIMARY KEY, source TEXT,url TEXT,title TEXT,summary TEXT,
          published TEXT,seen TEXT,digest TEXT, state TEXT DEFAULT 'pending',
          note TEXT DEFAULT '',reviewed TEXT, UNIQUE(url,digest));
        CREATE TABLE IF NOT EXISTS runs(source TEXT PRIMARY KEY, at TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS drafts(doc INTEGER PRIMARY KEY,status TEXT,at TEXT,info TEXT DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS calls(at TEXT,kind TEXT);
        CREATE TABLE IF NOT EXISTS schedule(day TEXT PRIMARY KEY);
        """)
        with c:
            yield c

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def download(url):
    req=Request(url,headers={'User-Agent':'AtlasResearch/1.2 RSS reader','Accept-Encoding':'identity'})
    with build_opener(NoRedirect).open(req,timeout=18) as r:
        return r.read(3000001)

def parse(raw,url):
    if len(raw)>3000000 or b'\x00' in raw or re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):
        raise ValueError('XML refusé')
    root=ET.fromstring(raw)
    def tag(el):
        return el.tag.split('}')[-1].lower()
    if tag(root) not in ('rss','rdf','feed'):
        raise ValueError('format inattendu')
    def clean(s):
        return ' '.join(html.unescape(re.sub('<[^>]+>',' ',s)).split())
    items=[]
    for el in root.iter():
        if tag(el) not in ('entry','item'):
            continue
        data={}
        for child in el:
            k=tag(child)
            if k=='link' and child.get('rel','alternate')!='alternate':
                continue
            v=child.get('href') or ''.join(child.itertext())
            if v.strip():
                data[k]=clean(v)
        link=data.get('link','')
        title=data.get('title','')[:350]
        if not title or not link or '\\' in link:
            continue
        try:
            u=urlsplit(urljoin(url,link))
            if u.scheme not in ('http','https') or u.netloc.lower()!=urlsplit(url).netloc:
                continue
        except ValueError:
            continue
        params=[(k,v) for k,v in parse_qsl(u.query) if not k.lower().startswith('utm_')]
        canon=u._replace(scheme='https',fragment='',query=urlencode(sorted(params))).geturl()
        summary=(data.get('description') or data.get('summary') or data.get('content',''))[:650]
        date=next((data[k] for k in ('pubdate','published','date','updated') if k in data),'')[:90]
        digest=hashlib.sha256((title+'\n'+summary).encode()).hexdigest()
        items.append((canon,title,summary,date,digest))
        if len(items)>=100:
            break
    if not items:
        raise ValueError('flux vide ou liens incompatibles')
    return items

def collect(fetch=download):
    for name,url in FEEDS.items():
        try:
            rows=parse(fetch(url),url)
            with db() as c:
                count=0
                for link,title,summary,date,digest in rows:
                    count+=c.execute('INSERT OR IGNORE INTO docs(source,url,title,summary,published,seen,digest) VALUES(?,?,?,?,?,?,?)',
                                     (name,link,title,summary,date,now(),digest)).rowcount
            status=f'{count} ajout(s) sur {len(rows)} entrées'
        except Exception as e:
            status='Échec • '+type(e).__name__+' '+str(e)[:100]
        with db() as c:
            c.execute('INSERT OR REPLACE INTO runs VALUES(?,?,?)',(name,now(),status))
        print(name,status,flush=True)

def due(t):
    hour=int(os.getenv('WATCH_HOUR_UTC','6'))
    if not 0<=hour<=23:
        raise ValueError('WATCH_HOUR_UTC 0–23')
    if t.hour<hour:
        return False
    with db() as c:
        return bool(c.execute('INSERT OR IGNORE INTO schedule VALUES(?)',(t.date().isoformat(),)).rowcount)

def related(title):
    mapping={'interest':'taux obligations','rates':'taux','inflation':'inflation','liquidity':'liquidité carnet',
             'monetary':'macroéconomie annonces','currency':'forex','exchange':'forex','bond':'obligations',
             'risk':'risque','volatility':'volatilité','option':'options','learning':'machine learning',
             'forecast':'prévision','crypto':'crypto','stock':'actions','equity':'actions'}
    query=' '.join(mapping.get(w,w) for w in words(title) if len(w)>3 and w not in ('with','from','that','what','this','euro','financial','market','paper'))
    return search(query)[:2] if query else []

def board(state,q,page):
    with db() as c:
        counts={r[0]:r[1] for r in c.execute('SELECT state,count(*) FROM docs GROUP BY state')}
        out=[dict(r) for r in c.execute("""SELECT * FROM docs WHERE state=? AND
           instr(lower(title||' '||summary||' '||note||' '||source),lower(?))>0 ORDER BY id DESC LIMIT 11 OFFSET ?""",(state,q,page*10))]
        for d in out[:10]:
            a=c.execute('SELECT * FROM drafts WHERE doc=?',(d['id'],)).fetchone()
            d['analysis']=dict(status=a['status'],at=a['at'],**json.loads(a['info'])) if a else None
            d['related']=related(d['title'])
            d['previous']=c.execute('SELECT max(id) FROM docs WHERE url=? AND id<?',(d['url'],d['id'])).fetchone()[0]
            d['newer']=c.execute('SELECT max(id) FROM docs WHERE url=? AND id>?',(d['url'],d['id'])).fetchone()[0]
        return dict(counts=counts,items=out[:10],more=len(out)>10,runs=[dict(r) for r in c.execute('SELECT * FROM runs ORDER BY source')])

def reviewed(query):
    q=words(query)
    if not q:
        return []
    with db() as c:
        docs=c.execute("""SELECT id,title,url,note,source FROM docs d WHERE state='accepted'
          AND NOT EXISTS(SELECT 1 FROM docs n WHERE n.url=d.url AND n.id>d.id)""")
        found=[(len(q & words(d['title']+' '+d['note'])),dict(d)) for d in docs]
    return [dict(id='V'+str(d['id']),domain=d['source'],title=d['title'],claim=d['note'],
            status='Note relue',limit='Annotation personnelle, vérifier la publication.',test='Réévaluer en cas de révision.',refs=[],url=d['url'])
            for score,d in sorted(found,key=lambda v:-v[0])[:2] if score]

if __name__=='__main__':
    if '--once' in sys.argv:
        collect()
    else:
        while True:
            if due(datetime.now(timezone.utc)):
                collect()
            time.sleep(60)
