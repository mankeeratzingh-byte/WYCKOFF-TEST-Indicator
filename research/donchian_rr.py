"""Risk:reward study for the Donchian breakout: same entry, different stops and exits.

Entry fixed: close beyond the 100-bar channel, 200 MA filter (as in the Sahi script).
Every trade risks the same money (fixed-risk sizing), so R is comparable across stop widths.

Exit variants:
  channel   : stop K x ATR, exit on close beyond the M-bar channel (current script, M=50)
  chandelier: stop K x ATR, then trail: highest close since entry - T x ATR (short mirrored),
              exit on a close through the trail
  be2R      : channel exit, stop moved to break-even once the trade reaches +2R (close basis)
  partial   : half off at +2R (limit), rest on the channel exit; stop to break-even after
  tighten   : channel exit, plus once +3R is reached the exit switches to a 20-bar channel

Chosen on the first 60% of each series pooled (USO, UNG, NIFTY), judged on the last 40%.
Cost 0.02R per trade (0.03R for partial: two exits).

Usage: python research/donchian_rr.py DATA_DIR
"""
import sys

import numpy as np
import pandas as pd

from donchian import SPLIT, atr

N, MA = 100, 200


def simulate(df: pd.DataFrame, k: float, mode: str, m: int = 50, t: float = 3.0) -> pd.DataFrame:
    o, h, l, c = (df[x].to_numpy(float) for x in ["Open", "High", "Low", "Close"])
    hh = df.High.rolling(N).max().shift(1).to_numpy()
    ll = df.Low.rolling(N).min().shift(1).to_numpy()
    xh = df.High.rolling(m).max().shift(1).to_numpy()
    xl = df.Low.rolling(m).min().shift(1).to_numpy()
    xh20 = df.High.rolling(20).max().shift(1).to_numpy()
    xl20 = df.Low.rolling(20).min().shift(1).to_numpy()
    a = atr(df).to_numpy()
    ma = df.Close.rolling(MA).mean().to_numpy()
    rows = []
    pos = 0
    for i in range(max(N, m, MA) + 1, len(df)):
        if pos != 0:
            done = False
            # stop (intrabar)
            if (pos > 0 and l[i] <= stop) or (pos < 0 and h[i] >= stop):
                px = min(stop, o[i]) if pos > 0 else max(stop, o[i])
                total += remaining * pos * (px - entry) / risk
                done = True
            else:
                # partial take-profit at +2R (intrabar limit)
                if mode == "partial" and remaining == 1.0:
                    tgt = entry + pos * 2 * risk
                    if (pos > 0 and h[i] >= tgt) or (pos < 0 and l[i] <= tgt):
                        px = max(tgt, o[i]) if pos > 0 else min(tgt, o[i])
                        total += 0.5 * pos * (px - entry) / risk
                        remaining = 0.5
                        stop = entry
                best = max(best, pos * (c[i] - entry) / risk)
                if mode in ("be2R",) and best >= 2 and pos * (stop - entry) < 0:
                    stop = entry
                if mode == "chandelier":
                    ext = max(ext, c[i]) if pos > 0 else min(ext, c[i])
                    trail = ext - pos * t * a[i]
                    hit = c[i] < trail if pos > 0 else c[i] > trail
                elif mode == "tighten" and best >= 3:
                    hit = c[i] < xl20[i] if pos > 0 else c[i] > xh20[i]
                else:
                    hit = c[i] < xl[i] if pos > 0 else c[i] > xh[i]
                if hit:
                    total += remaining * pos * (c[i] - entry) / risk
                    done = True
            if done:
                rows.append((df.index[ebar], total, best))
                pos = 0
                continue
        if pos == 0:
            up = c[i] > hh[i] and c[i] > ma[i]
            dn = c[i] < ll[i] and c[i] < ma[i]
            if (up or dn) and a[i] > 0:
                pos = 1 if up else -1
                entry, risk, ebar = c[i], k * a[i], i
                stop = entry - pos * risk
                remaining, total, best, ext = 1.0, 0.0, 0.0, c[i]
    return pd.DataFrame(rows, columns=["entry_date", "r", "mfe"])


def stats(r: pd.Series, cost: float) -> dict:
    r = r - cost
    if len(r) < 3:
        return dict(n=len(r))
    w, lo = r[r > 0], r[r <= 0]
    eq = r.cumsum()
    return dict(n=len(r), win=round(100 * len(w) / len(r), 1), avgR=round(r.mean(), 3),
                payoff=round(w.mean() / -lo.mean(), 2) if len(w) and len(lo) else np.nan,
                pf=round(w.sum() / -lo.sum(), 2) if lo.sum() < 0 else np.inf,
                t=round(r.mean() / (r.std(ddof=1) / np.sqrt(len(r))), 2),
                netR=round(r.sum(), 1), maxDD=round((eq.cummax() - eq).max(), 1))


if __name__ == "__main__":
    D = sys.argv[1]
    data = {n: pd.read_pickle(f"{D}/{f}_1d.pkl") for n, f in [("CRUDE", "USO"), ("NATGAS", "UNG"), ("NIFTY", "NIFTYmax")]}
    variants = []
    for k in [1.5, 2.0, 3.0]:
        variants += [(k, "channel", {}), (k, "be2R", {}), (k, "partial", {}), (k, "tighten", {})]
        variants += [(k, "chandelier", dict(t=t)) for t in [3.0, 4.0, 5.0]]
    rows = []
    for k, mode, extra in variants:
        cost = 0.03 if mode == "partial" else 0.02
        IS, OOS = [], []
        for name, df in data.items():
            tr = simulate(df, k, mode, **extra)
            cut = df.index[int(len(df) * SPLIT)]
            IS.append(tr[tr.entry_date < cut])
            OOS.append(tr[tr.entry_date >= cut])
        i, o = stats(pd.concat(IS).r, cost), stats(pd.concat(OOS).r, cost)
        label = mode + (f" T={extra['t']:g}" if extra else "")
        rows.append(dict(stopATR=k, exit=label, IS_avgR=i["avgR"], IS_payoff=i["payoff"], IS_maxDD=i["maxDD"],
                         OOS_n=o["n"], OOS_win=o["win"], OOS_avgR=o["avgR"], OOS_payoff=o["payoff"],
                         OOS_pf=o["pf"], OOS_t=o["t"], OOS_netR=o["netR"], OOS_maxDD=o["maxDD"]))
    r = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    base = r[(r.stopATR == 2.0) & (r.exit == "channel")]
    print("CURRENT SCRIPT (2 ATR stop, 50-bar channel exit):")
    print(base.to_string(index=False))
    print("\nAll variants, sorted by IN-SAMPLE avg R:")
    print(r.sort_values("IS_avgR", ascending=False).to_string(index=False))
