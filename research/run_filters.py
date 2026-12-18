"""Filter study for MA_Confirmation_RR_Sahi.pine.

Chooses filters on the first 60% of each series (in-sample) and reports the last
40% (out-of-sample) separately, pooled across NIFTY, crude and natural gas, so a
filter is only kept if it helps on data it was not picked on.

Usage: python research/run_filters.py DATA_DIR   (pickles from backtest_ma_rr.load)
"""
import itertools
import sys

import pandas as pd

from backtest_ma_rr import BASE_P, add_htf, indicators, run, signals, stats

DATA = sys.argv[1]
NAMES = ["NIFTY", "CRUDE", "NATGAS"]
SPLIT = 0.6


def trades_for(tf: str, p: dict, f: dict):
    rows = []
    for n in NAMES:
        df = pd.read_pickle(f"{DATA}/{n}_{tf}.pkl")
        d = indicators(df, p)
        if tf == "1h" and f.get("htf"):
            d = add_htf(d, pd.read_pickle(f"{DATA}/{n}_1d.pkl"), 50)
        b, s = signals(d, p, f)
        t = run(d, b, s, p)
        cut = d.index[int(len(d) * SPLIT)]
        t["inst"] = n
        t["oos"] = t.time >= cut
        rows.append(t)
    return pd.concat(rows, ignore_index=True)


FILTERS = {
    "adx25": dict(adx_min=25),
    "adx_rising": dict(adx_rising=True),
    "candle": dict(candle=True),
    "not_extended": dict(max_ext=1.0),
    "slow_slope": dict(slow_slope=True),
    "htf_daily50": dict(htf=True),
}

if __name__ == "__main__":
    for tf in ["1h", "1d"]:
        print(f"\n===== {tf} | pooled NIFTY+CRUDE+NATGAS | cost 0.05R/trade =====")
        res = []
        keys = [k for k in FILTERS if not (tf == "1d" and k == "htf_daily50")]
        combos = [()] + [(k,) for k in keys] + list(itertools.combinations(keys, 2)) + list(itertools.combinations(keys, 3))
        for combo in combos:
            f = {}
            for k in combo:
                f.update(FILTERS[k])
            t = trades_for(tf, BASE_P, f)
            i, o = stats(t[~t.oos]), stats(t[t.oos])
            res.append(dict(filters="+".join(combo) or "BASE (current script)",
                            IS_n=i["n"], IS_win=i["win"], IS_avgR=i["avgR"],
                            OOS_n=o["n"], OOS_win=o["win"], OOS_avgR=o["avgR"], OOS_pf=o["pf"]))
        r = pd.DataFrame(res)
        base = r.iloc[[0]]
        # Rank on in-sample only, need a minimum number of trades.
        top = r[r.IS_n >= 30].sort_values("IS_avgR", ascending=False).head(8)
        pd.set_option("display.width", 200)
        print(pd.concat([base, top]).drop_duplicates().to_string(index=False))
