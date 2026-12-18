"""Backtest of MA_Confirmation_RR_Sahi.pine rules in Python, used to test filters
before adding them to the Sahi script.

Mirrors the script: EMA fast/slow/trend, Wilder ATR / DMI / RSI, signals on closed
bars, entry at signal close, ATR stop, TP1 -> break-even, TP2 final, opposite-signal
exit with reversal, stop counted first when a bar touches both, gap fills at open.

Usage: python research/backtest_ma_rr.py   (downloads data with yfinance)
"""
import itertools
import sys

import numpy as np
import pandas as pd


# ---------------- indicators (Pine/Sahi definitions) ----------------
def ema(x: pd.Series, n: int) -> pd.Series:
    # Sahi: na until n bars, seeded with the SMA of the first n values.
    out = np.full(len(x), np.nan)
    a = 2.0 / (n + 1)
    v = x.to_numpy(float)
    if len(v) < n:
        return pd.Series(out, index=x.index)
    prev = v[:n].mean()
    out[n - 1] = prev
    for i in range(n, len(v)):
        prev = a * v[i] + (1 - a) * prev
        out[i] = prev
    return pd.Series(out, index=x.index)


def rma(x: pd.Series, n: int) -> pd.Series:
    out = np.full(len(x), np.nan)
    v = x.to_numpy(float)
    start = np.argmax(~np.isnan(v))
    if len(v) - start < n:
        return pd.Series(out, index=x.index)
    prev = np.nanmean(v[start:start + n])
    out[start + n - 1] = prev
    for i in range(start + n, len(v)):
        prev = (prev * (n - 1) + v[i]) / n
        out[i] = prev
    return pd.Series(out, index=x.index)


def indicators(df: pd.DataFrame, p: dict) -> pd.DataFrame:
    d = df.copy()
    c, h, l = d.Close, d.High, d.Low
    d["fast"] = ema(c, p["fast"])
    d["slow"] = ema(c, p["slow"])
    d["trend"] = ema(c, p["trend"])
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    tr.iloc[0] = h.iloc[0] - l.iloc[0]
    d["atr"] = rma(tr, 14)
    up, dn = h.diff(), -l.diff()
    plus = np.where((up > dn) & (up > 0), up, 0.0)
    minus = np.where((dn > up) & (dn > 0), dn, 0.0)
    trr = rma(tr, 14)
    d["dip"] = 100 * rma(pd.Series(plus, index=d.index), 14) / trr
    d["dim"] = 100 * rma(pd.Series(minus, index=d.index), 14) / trr
    dx = 100 * (d.dip - d.dim).abs() / (d.dip + d.dim)
    d["adx"] = rma(dx, 14)
    ch = c.diff()
    g = rma(ch.clip(lower=0), 14)
    ls = rma((-ch).clip(lower=0), 14)
    d["rsi"] = 100 - 100 / (1 + g / ls)
    rng = (h - l).replace(0, np.nan)
    d["clpos"] = (c - l) / rng
    d["body"] = (c - d.Open).abs() / rng
    d["ext"] = (c - d.slow) / d.atr  # distance from slow MA in ATRs
    d["htf"] = d["trend"]  # placeholder, replaced by caller when testing HTF
    return d


# ---------------- signals + filters ----------------
def signals(d: pd.DataFrame, p: dict, f: dict):
    cu = (d.fast > d.slow) & (d.fast.shift() <= d.slow.shift())
    cd = (d.fast < d.slow) & (d.fast.shift() >= d.slow.shift())
    tl = (d.Close > d.trend) & (d.trend > d.trend.shift(5))
    ts = (d.Close < d.trend) & (d.trend < d.trend.shift(5))
    al = (d.adx >= f.get("adx_min", 20)) & (d.dip > d.dim)
    as_ = (d.adx >= f.get("adx_min", 20)) & (d.dim > d.dip)
    rl = (d.rsi > 50) & (d.rsi < 70)
    rs = (d.rsi < 50) & (d.rsi > 30)
    if f.get("entry") == "pullback":
        # Trend already established (fast > slow > trend, all rising); price dips to the
        # slow MA and the bar closes back above the fast MA with a strong close.
        up = (d.fast > d.slow) & (d.slow > d.trend) & (d.slow > d.slow.shift(3)) & (d.trend > d.trend.shift(5))
        dnt = (d.fast < d.slow) & (d.slow < d.trend) & (d.slow < d.slow.shift(3)) & (d.trend < d.trend.shift(5))
        touchL = d.Low.rolling(3).min() <= d.slow
        touchS = d.High.rolling(3).max() >= d.slow
        cu = up & touchL & (d.Close > d.fast) & (d.Close.shift() <= d.fast.shift()) & (d.clpos >= 0.5)
        cd = dnt & touchS & (d.Close < d.fast) & (d.Close.shift() >= d.fast.shift()) & (d.clpos <= 0.5)
        rl = (d.rsi > 40) & (d.rsi < 70)
        rs = (d.rsi < 60) & (d.rsi > 30)
    buy = cu & tl & al & rl
    sell = cd & ts & as_ & rs
    if f.get("adx_rising"):
        buy &= d.adx > d.adx.shift(3)
        sell &= d.adx > d.adx.shift(3)
    if f.get("candle"):
        buy &= (d.clpos >= 0.6) & (d.body >= 0.4)
        sell &= (d.clpos <= 0.4) & (d.body >= 0.4)
    if f.get("max_ext"):
        buy &= d.ext <= f["max_ext"]
        sell &= d.ext >= -f["max_ext"]
    if f.get("htf"):
        buy &= d.Close > d.htf
        sell &= d.Close < d.htf
    if f.get("slow_slope"):
        buy &= d.slow > d.slow.shift(3)
        sell &= d.slow < d.slow.shift(3)
    ok = d[["fast", "slow", "trend", "atr", "adx", "rsi"]].notna().all(axis=1)
    return (buy & ok).to_numpy(), (sell & ok).to_numpy()


# ---------------- trade engine ----------------
def run(d: pd.DataFrame, buy, sell, p: dict):
    o, h, l, c, atr = (d[k].to_numpy(float) for k in ["Open", "High", "Low", "Close", "atr"])
    pos, trades = 0, []
    entry = stop = init = tp1 = tp2 = np.nan
    tp1hit, ebar = False, 0
    for i in range(len(d)):
        ex = None
        if pos != 0 and i > ebar:
            sh = l[i] <= stop if pos > 0 else h[i] >= stop
            th = h[i] >= tp2 if pos > 0 else l[i] <= tp2
            if sh:
                ex = min(stop, o[i]) if pos > 0 else max(stop, o[i])
            elif th:
                ex = max(tp2, o[i]) if pos > 0 else min(tp2, o[i])
            else:
                if not tp1hit and (h[i] >= tp1 if pos > 0 else l[i] <= tp1):
                    tp1hit = True
                    if p["be"]:
                        stop = entry
                if (pos > 0 and sell[i]) or (pos < 0 and buy[i]):
                    ex = c[i]
        if ex is not None:
            r = pos * (ex - entry) / abs(entry - init)
            trades.append((d.index[ebar], r))
            pos, tp1hit = 0, False
        nd = 1 if (pos == 0 and buy[i]) else -1 if (pos == 0 and sell[i]) else 0
        if nd:
            entry = c[i]
            stop = init = entry - nd * atr[i] * p["atr_mult"]
            risk = abs(entry - stop)
            tp1 = entry + nd * risk * p["tp1"]
            tp2 = entry + nd * risk * p["tp2"]
            pos, ebar, tp1hit = nd, i, False
    return pd.DataFrame(trades, columns=["time", "r"])


def stats(t: pd.DataFrame, cost_r: float = 0.05) -> dict:
    if len(t) == 0:
        return dict(n=0, win=np.nan, avgR=np.nan, pf=np.nan, netR=0.0)
    r = t.r - cost_r  # brokerage + slippage approximated as a fixed slice of R
    w, lo = r[r > 0].sum(), -r[r <= 0].sum()
    return dict(n=len(r), win=round(100 * (r > 0).mean(), 1), avgR=round(r.mean(), 3),
                pf=round(w / lo, 2) if lo > 0 else np.inf, netR=round(r.sum(), 1))


BASE_P = dict(fast=9, slow=21, trend=200, atr_mult=1.5, tp1=1.0, tp2=2.0, be=True)


def load(symbol: str, interval: str, period: str) -> pd.DataFrame:
    import yfinance as yf
    df = yf.download(symbol, interval=interval, period=period, auto_adjust=False, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def add_htf(d: pd.DataFrame, daily: pd.DataFrame, n: int = 50) -> pd.DataFrame:
    # Previous completed day's EMA(n): no lookahead.
    de = ema(daily.Close, n).shift(1)
    de.index = pd.to_datetime(de.index).date
    d = d.copy()
    d["htf"] = [de.get(ts.date(), np.nan) for ts in d.index]
    return d


if __name__ == "__main__":
    sys.exit("run research/run_filters.py")
