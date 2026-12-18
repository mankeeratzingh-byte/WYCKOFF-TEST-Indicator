"""Entry type x stop/target study, chosen in-sample (first 60%), reported out-of-sample."""
import itertools, sys
import pandas as pd
from backtest_ma_rr import BASE_P, indicators, run, signals, stats
DATA = sys.argv[1]; NAMES = ["NIFTY", "CRUDE", "NATGAS"]

def trades(tf, p, f):
    out = []
    for n in NAMES:
        d = indicators(pd.read_pickle(f"{DATA}/{n}_{tf}.pkl"), p)
        b, s = signals(d, p, f); t = run(d, b, s, p)
        t["inst"] = n; t["oos"] = t.time >= d.index[int(len(d) * 0.6)]; out.append(t)
    return pd.concat(out, ignore_index=True)

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    for tf in ["1h", "1d"]:
        rows = []
        for entry, adx, atrm, tp2, be in itertools.product(["cross", "pullback"], [20, 0], [1.5, 2.0], [1.5, 2.0, 3.0], [True, False]):
            p = dict(BASE_P, atr_mult=atrm, tp2=tp2, be=be); f = dict(entry=entry, adx_min=adx)
            t = trades(tf, p, f); i, o = stats(t[~t.oos]), stats(t[t.oos])
            rows.append(dict(entry=entry, adx=adx, atr=atrm, tp2=tp2, be=be, IS_n=i["n"], IS_win=i["win"], IS_avgR=i["avgR"],
                             OOS_n=o["n"], OOS_win=o["win"], OOS_avgR=o["avgR"], OOS_pf=o["pf"]))
        r = pd.DataFrame(rows)
        print(f"\n===== {tf}: top 10 by IN-SAMPLE avg R (min 30 IS trades), then their OOS =====")
        print(r[r.IS_n >= 30].sort_values("IS_avgR", ascending=False).head(10).to_string(index=False))
        print(f"--- {tf}: share of the 48 configs with OOS avgR > 0: {(r.OOS_avgR > 0).mean():.0%}")
