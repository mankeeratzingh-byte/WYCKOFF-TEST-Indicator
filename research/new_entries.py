"""Three instrument-specific entry methods, tested before any SahiScript is written.

1. NIFTY opening-range breakout (ORB), hourly bars: first hour (09:15-10:15) is the range.
2. Crude oil EIA inventory report (Wednesday 10:30 ET): trade the report hour's direction.
3. Natural gas overnight-gap fade, on sessions mapped to MCX hours (09:00-23:30 IST).

Each method has a small grid of variants. The variant is chosen on the first 60% of
dates (in-sample, IS) only; the last 40% (out-of-sample, OOS) is reported untouched.
Results are in R (1R = initial risk), net of a 0.05R cost per trade.

Data: Yahoo Finance via yfinance. ^NSEI = NIFTY spot (futures track it closely);
CL=F / NG=F = NYMEX continuous futures, proxies for MCX CRUDEOIL / NATURALGAS.

Usage: python research/new_entries.py DATA_DIR
"""
import itertools
import sys

import numpy as np
import pandas as pd

COST = 0.05
SPLIT = 0.6


def summarize(r: pd.Series) -> dict:
    r = r - COST
    if len(r) == 0:
        return dict(n=0, win=np.nan, avgR=np.nan, pf=np.nan, t=np.nan)
    w, lo = r[r > 0].sum(), -r[r <= 0].sum()
    t = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 2 and r.std() > 0 else np.nan
    return dict(n=len(r), win=round(100 * (r > 0).mean(), 1), avgR=round(r.mean(), 3),
                pf=round(w / lo, 2) if lo > 0 else np.inf, t=round(t, 2))


def manage(bars: pd.DataFrame, start: int, direction: int, entry: float, stop: float, target):
    """Walk bars after `start`; stop checked before target; exit at last bar close."""
    risk = abs(entry - stop)
    for k in range(start + 1, len(bars)):
        o, h, l = bars.Open.iat[k], bars.High.iat[k], bars.Low.iat[k]
        if (direction > 0 and l <= stop) or (direction < 0 and h >= stop):
            px = min(stop, o) if direction > 0 else max(stop, o)
            return direction * (px - entry) / risk
        if target is not None and ((direction > 0 and h >= target) or (direction < 0 and l <= target)):
            px = max(target, o) if direction > 0 else min(target, o)
            return direction * (px - entry) / risk
    return direction * (bars.Close.iat[-1] - entry) / risk


def daily_atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    tr = pd.concat([df.High - df.Low, (df.High - df.Close.shift()).abs(), (df.Low - df.Close.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


# ---------------- 1. NIFTY opening-range breakout ----------------
def nifty_orb(h1: pd.DataFrame, d1: pd.DataFrame, stop_mode: str, tp, max_or_atr, last_entry_hour: int):
    atr = daily_atr(d1).shift(1)  # previous day's ATR: no lookahead
    atr.index = pd.to_datetime(atr.index).date
    rows = []
    for day, bars in h1.groupby(h1.index.date):
        bars = bars.sort_index()
        if len(bars) < 4 or bars.index[0].strftime("%H:%M") != "09:15":
            continue
        orh, orl = bars.High.iat[0], bars.Low.iat[0]
        a = atr.get(day, np.nan)
        if np.isnan(a) or (max_or_atr and (orh - orl) > max_or_atr * a):
            continue
        for k in range(1, len(bars) - 1):  # never enter on the last bar
            if bars.index[k].hour > last_entry_hour:
                break
            c = bars.Close.iat[k]
            d = 1 if c > orh else -1 if c < orl else 0
            if d:
                stop = (orl if d > 0 else orh) if stop_mode == "range" else (orh + orl) / 2
                risk = abs(c - stop)
                if risk <= 0:
                    break
                tgt = None if tp is None else c + d * tp * risk
                rows.append((day, manage(bars, k, d, c, stop, tgt)))
                break
    return pd.DataFrame(rows, columns=["date", "r"])


# ---------------- 2. Crude EIA report hour ----------------
def crude_eia(h1: pd.DataFrame, mode: str, tp, min_range_mult: float):
    et = h1.tz_convert("America/New_York")
    hr_range = (et.High - et.Low).rolling(200).median().shift(1)
    rows = []
    for day, bars in et.groupby(et.index.date):
        if pd.Timestamp(day).weekday() != 2:  # Wednesday (holiday weeks move the report; ignored)
            continue
        bars = bars[(bars.index.hour >= 10) & (bars.index.hour <= 14)].sort_index()
        if len(bars) < 3 or bars.index[0].hour != 10:
            continue
        rb = bars.iloc[0]  # 10:00-11:00 ET bar contains the 10:30 release
        med = hr_range.loc[bars.index[0]]
        if np.isnan(med) or (rb.High - rb.Low) < min_range_mult * med or rb.Close == rb.Open:
            continue
        d = 1 if rb.Close > rb.Open else -1
        if mode == "fade":
            d = -d
        entry = rb.Close
        # Long: stop at the report bar's low. Short: at its high. (Momentum and fade alike.)
        stop = rb.Low if d > 0 else rb.High
        risk = abs(entry - stop)
        if risk < 0.25 * (rb.High - rb.Low):  # entry at the extreme: stop too close to be real
            continue
        tgt = None if tp is None else entry + d * tp * risk
        rows.append((day, manage(bars, 0, d, entry, stop, tgt)))
    return pd.DataFrame(rows, columns=["date", "r"])


# ---------------- 3. Natural gas gap fade on MCX-hour sessions ----------------
def ng_gap(h1: pd.DataFrame, min_gap_atr: float, stop_mult: float, roll_cap_atr: float = 3.0):
    ist = h1.tz_convert("Asia/Kolkata")
    ist = ist[(ist.index.hour >= 9) & (ist.index.hour <= 23)]
    sess = ist.groupby(ist.index.date).agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"))
    atr = daily_atr(sess).shift(1)
    rows = []
    prev_close = sess.Close.shift(1)
    for day, bars in ist.groupby(ist.index.date):
        bars = bars.sort_index()
        a, pc = atr.get(day, np.nan), prev_close.get(day, np.nan)
        if np.isnan(a) or np.isnan(pc) or len(bars) < 4:
            continue
        o = bars.Open.iat[0]
        gap = o - pc
        if abs(gap) < min_gap_atr * a or abs(gap) > roll_cap_atr * a:  # huge gaps: likely contract roll
            continue
        d = -1 if gap > 0 else 1  # fade the gap
        entry = o
        stop = entry - d * stop_mult * abs(gap)
        # Enter at the session open: treat the first bar as the first managed bar.
        pseudo = pd.concat([bars.iloc[[0]].assign(Open=o, High=o, Low=o, Close=o), bars])
        rows.append((day, manage(pseudo, 0, d, entry, stop, pc)))
    return pd.DataFrame(rows, columns=["date", "r"])


def evaluate(name: str, fn, grid: dict):
    out = []
    for vals in itertools.product(*grid.values()):
        kw = dict(zip(grid.keys(), vals))
        t = fn(**kw)
        if len(t) == 0:
            continue
        dates = sorted(t.date.unique())
        cut = dates[int(len(dates) * SPLIT)]
        i, o = summarize(t[t.date < cut].r), summarize(t[t.date >= cut].r)
        out.append({**{k: str(v) for k, v in kw.items()}, **{"IS_" + k: v for k, v in i.items()}, **{"OOS_" + k: v for k, v in o.items()}})
    r = pd.DataFrame(out)
    pick = r[r.IS_n >= 30].sort_values("IS_avgR", ascending=False)
    print(f"\n===== {name}: {len(r)} variants; top 5 by IN-SAMPLE avg R, with their OOS =====")
    print(pick.head(5).to_string(index=False))
    print(f"variants with OOS avgR > 0: {(r.OOS_avgR > 0).sum()} of {len(r)}")
    return r


if __name__ == "__main__":
    D = sys.argv[1]
    pd.set_option("display.width", 250)
    n1, nd = pd.read_pickle(f"{D}/NIFTY_1h.pkl"), pd.read_pickle(f"{D}/NIFTY_1d.pkl")
    cl, ng = pd.read_pickle(f"{D}/CRUDE_1h.pkl"), pd.read_pickle(f"{D}/NATGAS_1h.pkl")
    evaluate("NIFTY opening-range breakout (1h)",
             lambda **k: nifty_orb(n1, nd, **k),
             dict(stop_mode=["range", "mid"], tp=[1.0, 1.5, 2.0, None], max_or_atr=[None, 0.5, 0.35], last_entry_hour=[11, 13]))
    evaluate("CRUDE EIA report hour (1h)",
             lambda **k: crude_eia(cl, **k),
             dict(mode=["momentum", "fade"], tp=[1.0, 1.5, 2.0, None], min_range_mult=[0.0, 1.5, 2.5]))
    evaluate("NATGAS gap fade, MCX hours (1h)",
             lambda **k: ng_gap(ng, **k),
             dict(min_gap_atr=[0.2, 0.35, 0.5, 0.75], stop_mult=[0.75, 1.0, 1.5]))
