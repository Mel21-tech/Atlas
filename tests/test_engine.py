from datetime import date,timedelta
from app.engine import parse_csv,backtest

def test_backtest():
    csv='date,close\n'+''.join(f'{(date(2024,1,1)+timedelta(days=i)).isoformat()},{100+i*.2}\n' for i in range(80))
    rows=parse_csv(csv)
    result=backtest(rows)
    assert len(result['equity'])==80
    assert result['final_equity']>0
    assert result['trade_count']>=1

def test_reject_unsorted():
    import pytest
    csv='date,close\n'+''.join('2024-01-01,100\n' for _ in range(40))
    with pytest.raises(ValueError):parse_csv(csv)
