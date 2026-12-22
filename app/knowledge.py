"""Recherche locale sur les fiches validées."""
from pathlib import Path
import re, json, unicodedata, math
root=Path(__file__).parent
sources={s['id']:s for s in json.loads((root/'sources.json').read_text('utf8'))}
cards=[json.loads(line) for line in (root/'knowledge.jsonl').read_text('utf8').splitlines()]

def words(s):
    tokens=re.findall('[a-z0-9_]+',unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode())
    return {w.rstrip('s') if len(w)>4 else w for w in tokens if len(w)>1 and w not in "un une le la les des de du dans que est pour comment pourquoi avec sur qui sont et il au aux par mes quel quelle je peux tu mon ma expliquer moi fait ce en a ou peut qu on ca tous faire plus me donne explique".split()}

def tokens(c):
    return words(c['domain']+' '+c['title']),words(c['claim']+' '+c['limit']+' '+c['test'])
index=[tokens(c) for c in cards]

def search(query):
    q=words(query)
    if not query.strip():
        return cards
    weights={w:math.log((1+len(cards))/(1+sum(w in a or w in b for a,b in index)))+.1 for w in q}
    scores=[sum(weights[w]*(4 if w in a else 1) for w in q & (a|b)) for a,b in index]
    return [cards[i] for i in sorted(range(len(cards)),key=lambda i:-scores[i]) if scores[i]>0 and scores[i]>=max(scores)*.27][:4]

def render(items):
    def entry(c):
        if c.get("url"):
            return f"{c['id']} • Note relue • {c['title']}\n{c['claim']}\n{c['url']}"
        links='\n'.join(f"[{n}] {sources[n]['title']}\n{sources[n]['url']}" for n in c['refs'])
        return f"{c['id']} • {c['status']} • {c['title']}\n{c['claim']}\nLimite — {c['limit']}\nTest proposé — {c['test']}\n{links}"
    return '\n\n'.join(map(entry,items)) or "Aucune fiche pertinente. Reformule avec un mot-clé ou laisse le champ vide pour tout afficher."
