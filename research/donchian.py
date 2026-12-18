"""Donchian trend breakout, daily bars.

Rules (Turtle-style, long and short):
  Entry : close above the highest high of the previous N days (short: below the lowest low).
          Entry at that close.
  Stop  : entry -/+ K x ATR(20) at entry; this distance is 1R.
  Exit  : close below the lowest low of the previous M days (short: above the highest high),
          filled at that close, or the stop if hit first (gap through the stop fills at the open).
  Filter: optional 200-day MA: longs only above it, shorts only below it.
  One position at a time; an opposite breakout while in a trade is ignored until the exit.

Variants are chosen on the first 60% of each series pooled (in-sample), the last 40% is
reported untouched (out-of-sample). Cost 0.02R per trade (daily stops are wide).

Instruments: USO / UNG (ETFs that hold front futures, so roll costs are in the price: a
fair proxy for rolling MCX CRUDEOIL / NATURALGAS), ^NSEI (NIFTY), plus CL=F / NG=F
continuous futures as a cross-check (they contain roll gaps, so treat with care).

Usage: python research/donchian.py DATA_DIR
"""
import itertools
import sys

import numpy as np
import pandas as pd

COST = 0.02
SPLIT = 0.6


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    tr = pd.concat([df.High - df.Low, (df.High - df.Close.shift()).abs(), (df.Low - df.Close.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def donchian(df: pd.DataFrame, n: int, m: int, k: float, ma_filter: bool, longs=True, shorts=True) -> pd.DataFrame:
    o, h, l, c = (df[x].to_numpy(float) for x in ["Open", "High", "Low", "Close"])
    hh = df.High.rolling(n).max().shift(1).to_numpy()
    ll = df.Low.rolling(n).min().shift(1).to_numpy()
    xh = df.High.rolling(m).max().shift(1).to_numpy()
    xl = df.Low.rolling(m).min().shift(1).to_numpy()
    a = atr(df).to_numpy()
    ma = df.Close.rolling(200).mean().to_numpy()
    pos, entry, stop, risk, ebar = 0, 0.0, 0.0, 0.0, 0
    rows = []
    for i in range(max(n, m, 200) + 1, len(df)):
        if pos != 0:
            px = None
            if (pos > 0 and l[i] <= stop) or (pos < 0 and h[i] >= stop):
                px = min(stop, o[i]) if pos > 0 else max(stop, o[i])
            elif (pos > 0 and c[i] < xl[i]) or (pos < 0 and c[i] > xh[i]):
                px = c[i]
            if px is not None:
                rows.append((df.index[ebar], df.index[i], pos, pos * (px - entry) / risk, i - ebar))
                pos = 0
                continue  # no same-bar re-entry
        if pos == 0:
            up = c[i] > hh[i] and longs and (not ma_filter or c[i] > ma[i])
            dn = c[i] < ll[i] and shorts and (not ma_filter or c[i] < ma[i])
            if (up or dn) and a[i] > 0:
                pos = 1 if up else -1
                entry, risk, ebar = c[i], k * a[i], i
                stop = entry - pos * risk
    return pd.DataFrame(rows, columns=["entry_date", "exit_date", "dir", "r", "bars"])


def stats(r: pd.Series) -> dict:
    r = r - COST
    if len(r) < 3:
        return dict(n=len(r))
    wins, losses = r[r > 0], r[r <= 0]
    eq = r.cumsum()
    return dict(n=len(r), win=round(100 * len(wins) / len(r), 1), avgR=round(r.mean(), 3),
                avg_win=round(wins.mean(), 2) if len(wins) else np.nan,
                avg_loss=round(losses.mean(), 2) if len(losses) else np.nan,
                pf=round(wins.sum() / -losses.sum(), 2) if len(losses) and losses.sum() < 0 else np.inf,
                t=round(r.mean() / (r.std(ddof=1) / np.sqrt(len(r))), 2),
                maxDD_R=round((eq.cummax() - eq).max(), 1))


def split(t: pd.DataFrame, df: pd.DataFrame):
    cut = df.index[int(len(df) * SPLIT)]
    return t[t.entry_date < cut], t[t.entry_date >= cut]


if __name__ == "__main__":
    D = sys.argv[1]
    pd.set_option("display.width", 250)
    main = {n: pd.read_pickle(f"{D}/{f}_1d.pkl") for n, f in [("CRUDE(USO)", "USO"), ("NATGAS(UNG)", "UNG"), ("NIFTY", "NIFTYmax")]}
    check = {n: pd.read_pickle(f"{D}/{f}_1d.pkl") for n, f in [("CL=F", "CLmax"), ("NG=F", "NGmax")]}

    grid = dict(n=[20, 55, 100], m=[10, 20, 50], k=[2.0, 3.0], ma_filter=[False, True])
    rows = []
    for vals in itertools.product(*grid.values()):
        kw = dict(zip(grid, vals))
        if kw["m"] >= kw["n"]:
            continue
        IS, OOS = [], []
        for name, df in main.items():
            a, b = split(donchian(df, **kw), df)
            IS.append(a)
            OOS.append(b)
        i, o = stats(pd.concat(IS).r), stats(pd.concat(OOS).r)
        rows.append({**kw, **{"IS_" + x: y for x, y in i.items() if x in ("n", "win", "avgR")},
                     **{"OOS_" + x: y for x, y in o.items() if x in ("n", "win", "avgR", "avg_win", "pf", "t")}})
    r = pd.DataFrame(rows)
    print(f"{len(r)} variants (pooled CRUDE/NATGAS/NIFTY). OOS avgR > 0 in {(r.OOS_avgR > 0).sum()} of {len(r)}.")
    print("Top 6 by IN-SAMPLE avg R:")
    print(r.sort_values("IS_avgR", ascending=False).head(6).to_string(index=False))

    best = r.sort_values("IS_avgR", ascending=False).iloc[0]
    kw = dict(n=int(best.n), m=int(best.m), k=float(best.k), ma_filter=bool(best.ma_filter))
    print(f"\nChosen on in-sample: {kw}")
    for name, df in {**main, **check}.items():
        t = donchian(df, **kw)
        a, b = split(t, df)
        print(f"  {name:12s} IS {stats(a.r)}")
        print(f"  {'':12s} OOS {stats(b.r)}")
    allt = pd.concat([donchian(df, **kw).assign(inst=nm) for nm, df in main.items()])
    allt["year"] = pd.to_datetime(allt.exit_date).dt.year
    print("\nNet R by year (pooled main three):", allt.groupby("year").r.apply(lambda x: round((x - COST).sum(), 1)).to_dict())
    print("Long vs short avg R:", allt.groupby("dir").r.apply(lambda x: round((x - COST).mean(), 3)).to_dict())
    print("Share of trades reaching >= 2R:", round(100 * (allt.r >= 2).mean(), 1), "% | median bars held:", int(allt.bars.median()))
