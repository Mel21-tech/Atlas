import csv, io, math

def parse_csv(content: str):
    rows = list(csv.DictReader(io.StringIO(content)))
    if len(rows) < 35 or len(rows) > 100000:
        raise ValueError('CSV requires 35 to 100000 rows')
    out=[]; previous=None
    for row in rows:
        date=row['date']; close=float(row['close'])
        if not math.isfinite(close) or close<=0 or (previous is not None and date<=previous):
            raise ValueError('Dates must increase and close prices must be positive finite values')
        out.append({'date':date,'close':close}); previous=date
    return out

def backtest(rows, short=10, long=30, fee_bps=10, initial=10000):
    if not (2 <= short < long < len(rows)) or not (0 <= fee_bps <= 1000):
        raise ValueError('Invalid parameters')
    prices=[r['close'] for r in rows]
    cash=float(initial); units=0.0; equity=[]; trades=[]; last_signal=0
    for i,price in enumerate(prices):
        # signal calculated at close i-1, execution at close i; simplified next-bar fill
        if i>=long:
            j=i-1
            short_avg=sum(prices[j-short+1:j+1])/short
            long_avg=sum(prices[j-long+1:j+1])/long
            signal=int(short_avg>long_avg)
            if signal != last_signal:
                fee=fee_bps/10000
                if signal and cash>0:
                    units=cash/(price*(1+fee)); cash=0.0
                    trades.append({'date':rows[i]['date'],'side':'BUY','price':price})
                elif not signal and units>0:
                    cash=units*price*(1-fee); units=0.0
                    trades.append({'date':rows[i]['date'],'side':'SELL','price':price})
                last_signal=signal
        equity.append(round(cash+units*price,2))
    peak=equity[0]; dd=0
    for e in equity:
        peak=max(peak,e); dd=min(dd,e/peak-1)
    return {'final_equity':equity[-1], 'return_pct':round((equity[-1]/initial-1)*100,2), 'max_drawdown_pct':round(dd*100,2), 'trade_count':len(trades), 'equity':equity, 'dates':[r['date'] for r in rows], 'trades':trades, 'disclaimer':'Research only. Next-bar close fills, no spread/slippage/market impact; not execution-grade.'}
