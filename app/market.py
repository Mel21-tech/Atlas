"""Sources de données en lecture seule. Aucun identifiant courtier stocké."""
import math, os, time
from datetime import datetime, timezone, timedelta
from typing import Literal
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel,Field

router=APIRouter()
class Query(BaseModel):
    venue:Literal['Kraken','MT5']
    symbol:str=Field(pattern=r'^[A-Za-z0-9._#-]{1,24}$')
    minutes:Literal[1,15,60,240,1440]

def check(rows):
    if len(rows)<120:
        raise ValueError('120 bougies closes requises')
    last=0
    for t,o,h,l,c,v in rows:
        if not (last<t<=time.time() and 0<l<=min(o,c)<=max(o,c)<=h and v>=0 and all(math.isfinite(x) for x in (t,o,h,l,c,v))):
            raise ValueError('Série invalide')
        last=t
    return rows

def kraken(q):
    if q.symbol not in ('XBTEUR','ETHEUR','XBTUSD','ETHUSD'):
        raise ValueError('Kraken • choisir XBTEUR ou ETHEUR')
    response=httpx.get('https://api.kraken.com/0/public/OHLC',params={'pair':q.symbol,'interval':q.minutes},timeout=12)
    response.raise_for_status()
    obj=response.json()
    if obj['error']:
        raise ValueError('Flux indisponible')
    bars=next(v for k,v in obj['result'].items() if k!='last')
    return {'rows':check([[int(b[0]),*map(float,b[1:5]),float(b[6])] for b in bars[:-1]])}

def snapshot(q,mt):
    acc=mt.account_info()
    if not acc or acc.trade_mode!=getattr(mt,'ACCOUNT_TRADE_MODE_DEMO',0):
        raise ValueError('Compte de démonstration MT5 obligatoire')
    tf=getattr(mt,'TIMEFRAME_'+{1:'M1',15:'M15',60:'H1',240:'H4',1440:'D1'}[q.minutes])
    bars=mt.copy_rates_from_pos(q.symbol,tf,1,700)
    end=datetime.now(timezone.utc)
    deals=mt.history_deals_get(end-timedelta(days=30),end)
    positions=mt.positions_get()
    after=mt.account_info()
    if not after or (after.login,after.server,after.trade_mode)!=(acc.login,acc.server,acc.trade_mode):
        raise ValueError('Changement de compte')
    if bars is None or deals is None or positions is None:
        raise ValueError('Historique indisponible ou symbole inconnu')
    rows=check([[int(b['time']),*[float(b[k]) for k in ('open','high','low','close','tick_volume')]] for b in bars])
    return dict(rows=rows,account=dict(balance=acc.balance,equity=acc.equity,currency=acc.currency,
        positions=[[p.symbol,p.volume,p.profit] for p in positions],
        deals=[[d.time,d.symbol,'Achat' if d.type==0 else 'Vente',d.volume,d.price,d.profit+d.swap+d.commission+d.fee] for d in deals if d.type in (0,1)]))

@router.post('/api/market')
def market(q:Query):
    try:
        if q.venue=='Kraken':
            return kraken(q)
        if os.getenv('MT5_DEMO')!='1' or os.name!='nt':
            raise ValueError('MT5 nécessite le lancement Windows en mode démo')
        import MetaTrader5 as mt
        if not mt.initialize(timeout=12000):
            raise ValueError('Terminal MT5 indisponible')
        try:
            return snapshot(q,mt)
        finally:
            mt.shutdown()
    except ValueError as exc:
        raise HTTPException(400,str(exc)[:100])
    except Exception:
        raise HTTPException(502,'Lecture impossible. Contrôler le réseau, le fournisseur et le terminal.')
