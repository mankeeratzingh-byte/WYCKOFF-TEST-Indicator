"""Deterministic price/volume Wyckoff *candidate* classifier.

The model is an interpretation, not an institutional order-flow detector or a
replacement for discretionary Wyckoff schematic / point-and-figure analysis.
Only completed bars are supplied by the scheduled after-market runner.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import numpy as np
import pandas as pd

RANGE = 65
TREND = 30


@dataclass(frozen=True)
class Settings:
    range_bars: int = RANGE
    max_range_atr: float = 16.0
    boundary_tolerance: float = 0.005
    climax_rvol: float = 1.8
    breakout_rvol: float = 1.3
    pnfl_box_pct: float = 0.01
    pnfl_reversal: int = 3


def normalize(ohlcv: pd.DataFrame) -> pd.DataFrame:
    """Drop incomplete/missing/duplicate OHLCV bars and reject corrupt prices."""
    needed = ["Open", "High", "Low", "Close", "Volume"]
    if ohlcv is None or ohlcv.empty or any(x not in ohlcv for x in needed):
        return pd.DataFrame(columns=needed)
    df = ohlcv[needed].copy()
    df.index = pd.to_datetime(df.index).tz_localize(None) if getattr(df.index, 'tz', None) else pd.to_datetime(df.index)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for c in needed:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=needed)
    df = df[(df[needed[:4]] > 0).all(axis=1) & (df["Volume"] >= 0)]
    df = df[(df.High >= df.Low) & (df.High >= df[["Open", "Close"]].max(axis=1)) & (df.Low <= df[["Open", "Close"]].min(axis=1))]
    return df


def pivots(values: np.ndarray, mode: str, order: int = 3) -> list[float]:
    """Only confirmed swing points: look both left and right."""
    out: list[float] = []
    for j in range(order, len(values) - order):
        section = values[j - order : j + order + 1]
        val = values[j]
        if mode == "low" and val == section.min() and np.count_nonzero(section == val) == 1:
            out.append(float(val))
        if mode == "high" and val == section.max() and np.count_nonzero(section == val) == 1:
            out.append(float(val))
    return out


def point_figure_columns(closes: pd.Series, box: float, reversal: int = 3) -> list[tuple[str, int]]:
    """Close-only P&F, fixed absolute box; each column is direction and height in boxes."""
    prices = closes.dropna().to_numpy(dtype=float)
    if len(prices) < 2 or box <= 0 or reversal < 1:
        return []
    anchor = float(prices[0])
    direction = ""
    extremum = anchor
    columns: list[tuple[str, int]] = []
    for p in prices[1:]:
        if not direction:
            rise = int(np.floor((p - anchor + 1e-9) / box))
            fall = int(np.floor((anchor - p + 1e-9) / box))
            if rise >= reversal:
                direction = "X"; extremum = anchor + rise * box
                columns.append(("X", rise))
            elif fall >= reversal:
                direction = "O"; extremum = anchor - fall * box
                columns.append(("O", fall))
        elif direction == "X":
            rise = int(np.floor((p - extremum + 1e-9) / box))
            fall = int(np.floor((extremum - p + 1e-9) / box))
            if rise >= 1:
                extremum += rise * box
                columns[-1] = ("X", columns[-1][1] + rise)
            elif fall >= reversal:
                direction = "O"; extremum -= fall * box
                columns.append(("O", fall))
        else:
            fall = int(np.floor((extremum - p + 1e-9) / box))
            rise = int(np.floor((p - extremum + 1e-9) / box))
            if fall >= 1:
                extremum -= fall * box
                columns[-1] = ("O", columns[-1][1] + fall)
            elif rise >= reversal:
                direction = "X"; extremum += rise * box
                columns.append(("X", rise))
    return columns


def _truth(x: Optional[bool]) -> str:
    return "Pass" if x is True else "Fail" if x is False else "Unverified"


def analyze(symbol: str, raw: pd.DataFrame, benchmark: Optional[pd.DataFrame], settings: Settings = Settings()) -> Optional[dict]:
    """Returns latest candidate state and transparent nine-test approximation."""
    df = normalize(raw)
    min_bars = settings.range_bars + TREND + 25
    if len(df) < min_bars:
        return None
    cl = df.Close
    hi = df.High
    lo = df.Low
    vol = df.Volume
    i = len(df) - 1
    atr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1).ewm(alpha=1/14, adjust=False).mean()
    avgvol = vol.rolling(20).mean()
    rvols = vol / avgvol.replace(0, np.nan)
    upper = hi.rolling(settings.range_bars).max().shift(1)
    lower = lo.rolling(settings.range_bars).min().shift(1)
    spread = (hi - lo).clip(lower=0.000001)
    cp = (cl - lo) / spread
    body = (cl - df.Open).abs() / spread
    prev_change = (cl.shift(settings.range_bars) / cl.shift(settings.range_bars + TREND) - 1)
    base_width = (upper - lower) / atr.replace(0, np.nan)
    base = (base_width <= settings.max_range_atr) & (base_width >= 2)
    min20 = lo.rolling(20).min().shift(1)
    max20 = hi.rolling(20).max().shift(1)
    sc = (cl < cl.shift(12) * 0.94) & (lo <= min20) & (rvols >= settings.climax_rvol) & (cp > 0.35)
    bc = (cl > cl.shift(12) * 1.06) & (hi >= max20) & (rvols >= settings.climax_rvol) & (cp < 0.65)
    ps = (cl < cl.shift(12) * 0.94) & (lo <= lo.rolling(12).min().shift(1)) & (rvols > 1.25) & (cp > 0.55)
    psy = (cl > cl.shift(12) * 1.06) & (hi >= hi.rolling(12).max().shift(1)) & (rvols > 1.25) & (cp < 0.45)
    tolerance = settings.boundary_tolerance
    spring = base & (lo < lower * (1 - tolerance)) & (cl > lower) & (cp >= 0.65) & (rvols <= 1.4)
    utad = base & (hi > upper * (1 + tolerance)) & (cl < upper) & (cp <= 0.35) & (rvols <= 1.8)
    sos = base & (cl > upper) & (cl.shift() <= upper.shift()) & (rvols >= settings.breakout_rvol) & (cp >= 0.65) & (body > 0.4)
    sow = base & (cl < lower) & (cl.shift() >= lower.shift()) & (rvols >= settings.breakout_rvol) & (cp <= 0.35) & (body > 0.4)

    def most_recent(mask: pd.Series, lookback: int = 90) -> Optional[int]:
        hits = np.flatnonzero(mask.iloc[-lookback:].fillna(False).to_numpy())
        return len(df) - min(lookback, len(df)) + int(hits[-1]) if len(hits) else None

    def within(mask: pd.Series, lookback: int) -> bool:
        return bool(mask.iloc[-lookback:].fillna(False).any())

    sc_idx, bc_idx = most_recent(sc), most_recent(bc)
    ar = sc_idx is not None and 1 <= i - sc_idx <= 30 and bool((hi.iloc[sc_idx + 1 : i + 1] >= lo.iloc[sc_idx] * 1.05).any())
    ar_sell = bc_idx is not None and 1 <= i - bc_idx <= 30 and bool((lo.iloc[bc_idx + 1 : i + 1] <= hi.iloc[bc_idx] * 0.95).any())
    st = sc_idx is not None and 3 <= i - sc_idx <= 35 and ar and lo.iloc[i] <= lo.iloc[sc_idx] * 1.04 and rvols.iloc[i] < 0.9
    st_sell = bc_idx is not None and 3 <= i - bc_idx <= 35 and ar_sell and hi.iloc[i] >= hi.iloc[bc_idx] * 0.96 and rvols.iloc[i] < 0.9
    s_idx, w_idx = most_recent(sos), most_recent(sow)
    lps = s_idx is not None and 2 <= i - s_idx <= 15 and lo.iloc[i] <= upper.iloc[s_idx] * (1 + 2 * tolerance) and cl.iloc[i] >= upper.iloc[s_idx] and rvols.iloc[i] <= 1.1
    lpsy = w_idx is not None and 2 <= i - w_idx <= 15 and hi.iloc[i] >= lower.iloc[w_idx] * (1 - 2 * tolerance) and cl.iloc[i] <= lower.iloc[w_idx] and rvols.iloc[i] <= 1.1

    down_prev = bool(prev_change.iloc[i] < -0.06)
    up_prev = bool(prev_change.iloc[i] > 0.06)
    in_base = bool(base.iloc[i])
    has_spring = within(spring, 15)
    has_utad = within(utad, 15)
    has_sos = within(sos, 15)
    has_sow = within(sow, 15)
    phase = "Unclassified / trend"
    code = 0
    if has_sos: phase, code = "Accumulation D/E - SOS/markup", 4
    elif has_sow: phase, code = "Distribution D/E - SOW/markdown", -4
    elif has_spring: phase, code = "Accumulation C - Spring", 3
    elif has_utad: phase, code = "Distribution C - UTAD", -3
    elif in_base and down_prev: phase, code = "Possible Accumulation B", 2
    elif in_base and up_prev: phase, code = "Possible Distribution B", -2
    elif sc.iloc[i]: phase, code = "Possible Accumulation A - SC", 1
    elif bc.iloc[i]: phase, code = "Possible Distribution A - BC", -1

    weekly = cl.resample("W-FRI").last().dropna()
    # An unfinished week is never considered a confirmed higher timeframe bar.
    if len(weekly) and df.index[-1].date() < weekly.index[-1].date():
        weekly = weekly.iloc[:-1]
    weekly_ema = weekly.ewm(span=13, adjust=False).mean()
    weekly_trend = "Neutral"
    if len(weekly_ema) >= 18:
        weekly_trend = "Up" if weekly.iloc[-1] > weekly_ema.iloc[-1] and weekly_ema.iloc[-1] > weekly_ema.iloc[-5] else "Down" if weekly.iloc[-1] < weekly_ema.iloc[-1] and weekly_ema.iloc[-1] < weekly_ema.iloc[-5] else "Sideways"

    relative_return: Optional[float] = None
    if benchmark is not None:
        bench = normalize(benchmark).Close
        # Compare actual intersecting dates to avoid mismatched/late closes.
        pair = pd.concat([cl.rename("stock"), bench.rename("bench")], axis=1, join="inner").dropna()
        if len(pair) >= 64:
            relative_return = float((pair.stock.iloc[-1] / pair.stock.iloc[-64] - 1 - (pair.bench.iloc[-1] / pair.bench.iloc[-64] - 1)) * 100)

    lows = pivots(lo.iloc[-95:].to_numpy(), "low")
    highs = pivots(hi.iloc[-95:].to_numpy(), "high")
    higher_lows = len(lows) >= 2 and lows[-1] > lows[-2]
    lower_highs = len(highs) >= 2 and highs[-1] < highs[-2]
    higher_highs = len(highs) >= 2 and highs[-1] > highs[-2]
    lower_lows = len(lows) >= 2 and lows[-1] < lows[-2]
    avg = cl.ewm(span=30, adjust=False).mean()
    trend_broken_up = bool(cl.iloc[i] > avg.iloc[i] and avg.iloc[i] > avg.iloc[i - 5])
    trend_broken_down = bool(cl.iloc[i] < avg.iloc[i] and avg.iloc[i] < avg.iloc[i - 5])
    upvol = float(vol.iloc[-30:][cl.diff().iloc[-30:] > 0].mean())
    downvol = float(vol.iloc[-30:][cl.diff().iloc[-30:] < 0].mean())
    demand = np.isfinite(upvol) and np.isfinite(downvol) and upvol > downvol
    supply = np.isfinite(upvol) and np.isfinite(downvol) and downvol > upvol

    support, resistance = float(lower.iloc[i]), float(upper.iloc[i])
    box = max(float(cl.iloc[i]) * settings.pnfl_box_pct, 0.01)
    pf = point_figure_columns(cl.iloc[-settings.range_bars:], box, settings.pnfl_reversal)
    # Indicative horizontal column count, NOT a textbook Wyckoff P&F count.
    # Classical Wyckoff count line, phases and LPS anchoring require human review.
    cause = len(pf) if in_base and 2 <= len(pf) <= 60 else 0
    bull_target = resistance + cause * box * settings.pnfl_reversal if cause else None
    bear_target = max(0, support - cause * box * settings.pnfl_reversal) if cause else None
    entry = float(cl.iloc[i])
    bull_risk = entry - support * (1 - tolerance)
    bear_risk = resistance * (1 + tolerance) - entry
    bull_rr = (bull_target - entry) / bull_risk if bull_target is not None and bull_risk > 0 and bull_target > entry else None
    bear_rr = (entry - bear_target) / bear_risk if bear_target is not None and bear_risk > 0 and bear_target < entry else None
    bull_tests = {
        "1 Prior downside P&F objective achieved": None,
        "2 Demand volume outweighs supply": bool(demand),
        "3 Preliminary support / selling climax": bool(within(sc | ps, 90)),
        "4 Stronger than NIFTY benchmark (63 sessions)": None if relative_return is None else bool(relative_return > 0),
        "5 Downward stride broken (EMA proxy)": trend_broken_up,
        "6 Higher reaction lows": higher_lows,
        "7 Higher rally highs": higher_highs,
        "8 Horizontal base after a decline": bool(in_base and down_prev),
        "9 Indicative reward / risk >= 3": None if bull_rr is None else bool(bull_rr >= 3),
    }
    bear_tests = {
        "1 Prior upside P&F objective achieved": None,
        "2 Supply volume outweighs demand": bool(supply),
        "3 Preliminary supply / buying climax": bool(within(bc | psy, 90)),
        "4 Weaker than NIFTY benchmark (63 sessions)": None if relative_return is None else bool(relative_return < 0),
        "5 Upward stride broken (EMA proxy)": trend_broken_down,
        "6 Lower rally highs": lower_highs,
        "7 Lower reaction lows": lower_lows,
        "8 Horizontal crown after an advance": bool(in_base and up_prev),
        "9 Indicative reward / risk >= 3": None if bear_rr is None else bool(bear_rr >= 3),
    }
    bpass = sum(x is True for x in bull_tests.values())
    spass = sum(x is True for x in bear_tests.values())
    # Higher score requires hard price confirmation, not just a range hypothesis.
    bull_score = min(100, bpass * 10 + (15 if has_spring else 0) + (20 if has_sos else 0) + (5 if lps else 0))
    bear_score = min(100, spass * 10 + (15 if has_utad else 0) + (20 if has_sow else 0) + (5 if lpsy else 0))
    latest_event = "SOS" if sos.iloc[i] else "SOW" if sow.iloc[i] else "Spring" if spring.iloc[i] else "UTAD" if utad.iloc[i] else "SC" if sc.iloc[i] else "BC" if bc.iloc[i] else "ST" if st or st_sell else "LPS" if lps else "LPSY" if lpsy else "No new event"
    return {
        "Symbol": symbol,
        "As of": str(df.index[-1].date()),
        "Close": round(entry, 2),
        "Phase": phase,
        "Phase code": code,
        "Weekly trend": weekly_trend,
        "Event today": latest_event,
        "Bull score": bull_score,
        "Bear score": bear_score,
        "Buying tests": f"{bpass}/9",
        "Selling tests": f"{spass}/9",
        "Buy tests detail": " | ".join(f"{k}: {_truth(v)}" for k, v in bull_tests.items()),
        "Sell tests detail": " | ".join(f"{k}: {_truth(v)}" for k, v in bear_tests.items()),
        "Relative strength %": round(relative_return, 2) if relative_return is not None else None,
        "Relative volume": round(float(rvols.iloc[i]), 2) if np.isfinite(rvols.iloc[i]) else None,
        "Support": round(support, 2),
        "Resistance": round(resistance, 2),
        "P&F columns": cause,
        "P&F box": round(box, 3),
        "Indicative bull target": round(bull_target, 2) if bull_target is not None else None,
        "Indicative bear target": round(bear_target, 2) if bear_target is not None else None,
        "Indicative bullish R:R": round(bull_rr, 2) if bull_rr is not None else None,
        "Indicative bearish R:R": round(bear_rr, 2) if bear_rr is not None else None,
        "TradingView chart": f"https://www.tradingview.com/chart/?symbol=NSE%3A{symbol}",
    }
