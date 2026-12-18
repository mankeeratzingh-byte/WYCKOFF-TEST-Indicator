"""NIFTY opening-range breakout on 15-minute bars.

Opening range (OR) = first 15, 30 or 60 minutes from 09:15. Entry on the first 15-minute
close outside the OR (one trade per day), stop at the OR midpoint or the far side, exit at
a target or at the day's last bar. Costs are in index points per round trip, the way they
actually hit NIFTY futures. Variant chosen on the first 60% of days at the chosen cost;
the last 40% is reported untouched.

Input: a CSV with a datetime column (or date + time columns) and open/high/low/close
(any capitalisation; volume optional), in IST, or a pickle from backtest_ma_rr.load.

Usage: python research/orb_15m.py FILE [cost_points=10]
"""
import itertools
import sys

import numpy as np
import pandas as pd

from new_entries import manage

SPLIT = 0.6


def load_any(path: str) -> pd.DataFrame:
    if path.endswith(".pkl"):
        df = pd.read_pickle(path)
    else:
        df = pd.read_csv(path)
        cols = {c.lower().strip(): c for c in df.columns}
        if "datetime" in cols:
            ts = pd.to_datetime(df[cols["datetime"]], dayfirst=True)
        elif "date" in cols and "time" in cols:
            ts = pd.to_datetime(df[cols["date"]].astype(str) + " " + df[cols["time"]].astype(str), dayfirst=True)
        else:
            ts = pd.to_datetime(df[df.columns[0]], dayfirst=True)
        df = df.rename(columns={cols[k]: k.capitalize() for k in ["open", "high", "low", "close"]})
        df.index = ts
    if df.index.tz is not None:
        df.index = df.index.tz_convert("Asia/Kolkata").tz_localize(None)
    df = df[["Open", "High", "Low", "Close"]].astype(float).dropna().sort_index()
    df = df[~df.index.duplicated()]
    return df[(df.index.time >= pd.Timestamp("09:15").time()) & (df.index.time <= pd.Timestamp("15:30").time())]


def orb(df: pd.DataFrame, or_bars: int, stop_mode: str, tp, last_entry: str):
    cutoff = pd.Timestamp(last_entry).time()
    rows = []
    for day, b in df.groupby(df.index.date):
        if len(b) < or_bars + 4 or b.index[0].strftime("%H:%M") != "09:15":
            continue
        orh, orl = b.High.iloc[:or_bars].max(), b.Low.iloc[:or_bars].min()
        for k in range(or_bars, len(b) - 1):
            if b.index[k].time() > cutoff:
                break
            c = b.Close.iat[k]
            d = 1 if c > orh else -1 if c < orl else 0
            if d:
                stop = (orl if d > 0 else orh) if stop_mode == "range" else (orh + orl) / 2
                risk = abs(c - stop)
                if risk > 0:
                    tgt = None if tp is None else c + d * tp * risk
                    rows.append((day, d, risk, manage(b, k, d, c, stop, tgt)))
                break
    return pd.DataFrame(rows, columns=["date", "dir", "risk", "r"])


def net(t: pd.DataFrame, cost: float) -> pd.Series:
    return t.r - cost / t.risk


def describe(rr: pd.Series) -> str:
    if len(rr) < 3:
        return f"n={len(rr)}"
    t = rr.mean() / (rr.std(ddof=1) / np.sqrt(len(rr)))
    return f"n={len(rr):4d} win {100 * (rr > 0).mean():5.1f}% avg {rr.mean():+.3f}R t {t:+.2f}"


if __name__ == "__main__":
    df = load_any(sys.argv[1])
    cost = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    days = sorted(set(df.index.date))
    print(f"{len(df)} bars, {len(days)} days, {days[0]} to {days[-1]}; cost {cost:g} pts round trip")
    rows = []
    grid = dict(or_bars=[1, 2, 4], stop_mode=["mid", "range"], tp=[1.0, 1.5, 2.0, None], last_entry=["10:45", "12:00", "14:00"])
    for vals in itertools.product(*grid.values()):
        kw = dict(zip(grid, vals))
        t = orb(df, **kw)
        if len(t) == 0:
            continue
        cut = days[int(len(days) * SPLIT)]
        a, b = net(t[t.date < cut], cost), net(t[t.date >= cut], cost)
        rows.append({**{k: str(v) for k, v in kw.items()}, "IS_n": len(a), "IS_avgR": round(a.mean(), 3),
                     "OOS_n": len(b), "OOS_win": round(100 * (b > 0).mean(), 1), "OOS_avgR": round(b.mean(), 3),
                     "med_risk_pts": round(t.risk.median())})
    r = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    print(f"\n{len(r)} variants; {(r.OOS_avgR > 0).sum()} positive on later data. Top 8 by EARLIER-data avg R:")
    print(r.sort_values("IS_avgR", ascending=False).head(8).to_string(index=False))
    best = r.sort_values("IS_avgR", ascending=False).iloc[0]
    kw = dict(or_bars=int(best.or_bars), stop_mode=best.stop_mode, tp=None if best.tp == "None" else float(best.tp), last_entry=best.last_entry)
    t = orb(df, **kw)
    print(f"\nChosen variant {kw}:")
    for c in [0, 5, 10, 15]:
        print(f"  cost {c:2d} pts | all days: {describe(net(t, c))}")
    t["year"] = pd.to_datetime(t.date).dt.year
    print("  by year at chosen cost:", {y: round(net(g, cost).mean(), 3) for y, g in t.groupby("year")})
