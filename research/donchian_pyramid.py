"""Risk-neutral pyramiding for the Donchian breakout.

Base trade: entry on the 100-bar breakout (200 MA filter), stop 2 x ATR = 1R, exit on the
50-bar channel (as the Sahi script). Pyramid: when a close reaches entry + 1R (one add) and
optionally entry + 2R (second add), add one more unit at that close and move the stop for
ALL units to the price that keeps the worst case at or above -1R in total:
  after add 1: stop = first entry  -> unit 1 at 0, unit 2 risks 1R: total worst case -1R
  after add 2: stop = second entry -> unit 1 +1R, unit 2 0, unit 3 -1R: worst case 0R
So the money at risk never exceeds the original 1R. Result is in R of that original risk.
Cost 0.02R per unit. Chosen on the first 60%, judged on the last 40%.
Usage: python research/donchian_pyramid.py DATA_DIR
"""
import sys
import numpy as np
import pandas as pd
from donchian import SPLIT, atr
from donchian_rr import stats

def simulate(df, max_adds, k=2.0, n=100, m=50):
    o, h, l, c = (df[x].to_numpy(float) for x in ["Open", "High", "Low", "Close"])
    hh = df.High.rolling(n).max().shift(1).to_numpy(); ll = df.Low.rolling(n).min().shift(1).to_numpy()
    xh = df.High.rolling(m).max().shift(1).to_numpy(); xl = df.Low.rolling(m).min().shift(1).to_numpy()
    a = atr(df).to_numpy(); ma = df.Close.rolling(200).mean().to_numpy()
    rows, pos = [], 0
    for i in range(max(n, m, 200) + 1, len(df)):
        if pos != 0:
            px = None
            if (pos > 0 and l[i] <= stop) or (pos < 0 and h[i] >= stop):
                px = min(stop, o[i]) if pos > 0 else max(stop, o[i])
            elif (pos > 0 and c[i] < xl[i]) or (pos < 0 and c[i] > xh[i]):
                px = c[i]
            if px is not None:
                r = sum(pos * (px - e) for e in entries) / risk
                rows.append((df.index[ebar], r, len(entries)))
                pos = 0
                continue
            adds = len(entries) - 1
            if adds < max_adds and pos * (c[i] - entries[0]) >= (adds + 1) * risk:
                entries.append(c[i])
                stop = entries[-2]  # previous entry: total worst case stays <= 1R
        if pos == 0:
            up = c[i] > hh[i] and c[i] > ma[i]; dn = c[i] < ll[i] and c[i] < ma[i]
            if (up or dn) and a[i] > 0:
                pos = 1 if up else -1
                risk, ebar = k * a[i], i
                entries = [c[i]]
                stop = c[i] - pos * risk
    return pd.DataFrame(rows, columns=["entry_date", "r", "units"])

if __name__ == "__main__":
    D = sys.argv[1]
    data = {nm: pd.read_pickle(f"{D}/{f}_1d.pkl") for nm, f in [("CRUDE", "USO"), ("NATGAS", "UNG"), ("NIFTY", "NIFTYmax")]}
    pd.set_option("display.width", 250)
    rows = []
    for adds in [0, 1, 2]:
        IS, OOS, per = [], [], {}
        for nm, df in data.items():
            t = simulate(df, adds); cut = df.index[int(len(df) * SPLIT)]
            t["cost"] = 0.02 * t.units
            IS.append(t[t.entry_date < cut]); OOS.append(t[t.entry_date >= cut])
            b = t[t.entry_date >= cut]; per[nm] = round((b.r - b.cost).mean(), 3)
        i = pd.concat(IS); o = pd.concat(OOS)
        si = stats(i.r - i.cost, 0.0); so = stats(o.r - o.cost, 0.0)
        rows.append(dict(adds=adds, IS_avgR=si["avgR"], IS_maxDD=si["maxDD"], OOS_n=so["n"], OOS_win=so["win"], OOS_avgR=so["avgR"],
                         OOS_payoff=so["payoff"], OOS_pf=so["pf"], OOS_t=so["t"], OOS_netR=so["netR"], OOS_maxDD=so["maxDD"],
                         **{"OOS_" + k: v for k, v in per.items()}))
    print(pd.DataFrame(rows).to_string(index=False))
