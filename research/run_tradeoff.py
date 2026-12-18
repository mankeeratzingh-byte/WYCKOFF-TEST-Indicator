"""Win rate vs expectancy trade-off: stop width x target, break-even off, crossover entry, no ADX."""
import itertools, sys
import pandas as pd
from backtest_ma_rr import BASE_P, indicators, run, signals, stats
from run_structure import trades
pd.set_option("display.width", 220)
for tf in ["1h", "1d"]:
    rows = []
    for atrm, tp2 in itertools.product([1.5, 2.0, 3.0], [1.0, 1.5, 2.0]):
        p = dict(BASE_P, atr_mult=atrm, tp2=tp2, tp1=min(1.0, tp2), be=False)
        t = trades(tf, p, dict(adx_min=0))
        i, o = stats(t[~t.oos]), stats(t[t.oos])
        per = {n: stats(t[t.oos & (t.inst == n)])["avgR"] for n in ["NIFTY", "CRUDE", "NATGAS"]}
        rows.append(dict(atr=atrm, tp2=tp2, IS_n=i["n"], IS_win=i["win"], IS_avgR=i["avgR"], OOS_n=o["n"], OOS_win=o["win"], OOS_avgR=o["avgR"],
                         OOS_NIFTY=per["NIFTY"], OOS_CRUDE=per["CRUDE"], OOS_NATGAS=per["NATGAS"]))
    print(f"\n===== {tf} (crossover, ADX off, break-even off, cost 0.05R) =====")
    print(pd.DataFrame(rows).to_string(index=False))
