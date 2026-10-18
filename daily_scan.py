"""Daily NIFTY 500 screening runner; designed for GitHub Actions after NSE close."""
import csv
import io
import json
import os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from wyckoff_engine import analyze

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data"
CONSTITUENT_SOURCES = [
    "https://niftyindices.com/IndexConstituent/ind_nifty500list.csv",
    "https://raw.githubusercontent.com/BKKB20/nse-index-history/main/current_members/NIFTY_500.csv",
]


def constituents():
    override = ROOT / "symbols_override.csv"
    if override.exists():
        symbols = read_symbols(override.read_text(encoding="utf-8-sig"))
        if symbols: return symbols, "User-provided symbols_override.csv"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; Wyckoff research scanner)", "Accept": "text/csv,*/*"}
    for source in CONSTITUENT_SOURCES:
        try:
            response = requests.get(source, headers=headers, timeout=20)
            response.raise_for_status()
            symbols = read_symbols(response.content.decode("utf-8-sig"))
            if 450 <= len(symbols) <= 550:
                return symbols, source
        except Exception as exc:
            print(f"Constituent source unavailable: {source}: {exc}")
    raise RuntimeError("Cannot retrieve a current NIFTY 500 constituent list. Supply symbols_override.csv; no silent fallback to a partial universe.")


def read_symbols(text):
    result = []
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames: return []
    key = next((x for x in reader.fieldnames if x.strip().lower() == "symbol"), reader.fieldnames[0])
    for row in reader:
        symbol = str(row.get(key, "")).strip().upper()
        if symbol and symbol not in result and symbol.replace("-", "").replace("&", "").isalnum():
            result.append(symbol)
    return result


def split_batch(data, tickers):
    out = {}
    if data is None or data.empty: return out
    for symbol in tickers:
        try:
            view = data[symbol] if isinstance(data.columns, pd.MultiIndex) and symbol in data.columns.get_level_values(0) else data.xs(symbol, axis=1, level=1) if isinstance(data.columns, pd.MultiIndex) and symbol in data.columns.get_level_values(1) else data if len(tickers) == 1 else None
            if view is not None and not view.empty:
                out[symbol] = view.copy()
        except (KeyError, ValueError):
            continue
    return out


def load_history(tickers, batch_size=20):
    import yfinance as yf
    """Download in small batches to reduce bulk-query failures; no stale fills."""
    histories = {}
    for start in range(0, len(tickers), batch_size):
        batch = tickers[start:start + batch_size]
        try:
            data = yf.download(batch, period="2y", interval="1d", group_by="ticker", progress=False, auto_adjust=True, threads=8, timeout=20, multi_level_index=True)
            histories.update(split_batch(data, batch))
        except Exception as exc:
            print(f"Batch {start // batch_size + 1} failed: {exc}")
        print(f"Retrieved {len(histories)} / {len(tickers)} tickers", flush=True)
    return histories


def main():
    import yfinance as yf
    started = datetime.now(ZoneInfo("Asia/Kolkata"))
    symbols, source = constituents()
    histories = load_history([s + ".NS" for s in symbols])
    # Map full Yahoo Finance ticker into base NSE ticker.
    try:
        bench_h = yf.download("^NSEI", period="2y", interval="1d", progress=False, auto_adjust=True, threads=False, timeout=20, multi_level_index=True)
        benchmark = split_batch(bench_h, ["^NSEI"]).get("^NSEI")
    except Exception as exc:
        print(f"Benchmark unavailable: {exc}")
        benchmark = None
    rows = []
    failed = []
    for sym in symbols:
        raw = histories.get(sym + ".NS")
        try:
            row = analyze(sym, raw, benchmark)
            if row is None:
                failed.append(sym)
            else:
                rows.append(row)
        except Exception as exc:
            failed.append(sym)
            print(f"{sym} analysis failed: {exc}")
    if len(rows) < 0.85 * len(symbols):
        raise RuntimeError(f"Incomplete scan: only {len(rows)}/{len(symbols)} symbols have valid OHLCV. Preserving prior snapshot; inspect download logs.")
    market_weekly_trend = "Unknown"
    if benchmark is not None and not benchmark.empty:
        benchmark_close = benchmark["Close"].dropna().resample("W-FRI").last().dropna()
        current_date = pd.Timestamp(rows[0]["As of"])
        if len(benchmark_close) and current_date < benchmark_close.index[-1]:
            benchmark_close = benchmark_close.iloc[:-1]
        b_ema = benchmark_close.ewm(span=13, adjust=False).mean()
        if len(b_ema) >= 18:
            market_weekly_trend = "Up" if benchmark_close.iloc[-1] > b_ema.iloc[-1] and b_ema.iloc[-1] > b_ema.iloc[-5] else "Down" if benchmark_close.iloc[-1] < b_ema.iloc[-1] and b_ema.iloc[-1] < b_ema.iloc[-5] else "Sideways"
    result = pd.DataFrame(rows).sort_values(["Bull score", "Bear score"], ascending=[False, False])
    OUT.mkdir(exist_ok=True)
    result.to_csv(OUT / "latest.csv", index=False, float_format="%.3f")
    metadata = {
        "run_at_ist": started.isoformat(timespec="seconds"),
        "constituent_source": source,
        "universe_count": len(symbols),
        "analyzed_count": len(rows),
        "failed_count": len(failed),
        "failed_symbols": failed,
        "earliest_bar_date": min(r["As of"] for r in rows),
        "latest_bar_date": max(r["As of"] for r in rows),
        "benchmark": "NIFTY 50 (^NSEI)" if benchmark is not None else "Unavailable; relative strength unverified",
        "benchmark_weekly_trend": market_weekly_trend,
        "note": "Heuristic Wyckoff candidates. 9 tests are proxies, first P&F objective check is unverified; targets are illustrative, not exact Wyckoff counts.",
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in metadata.items() if k != "failed_symbols"}, indent=2))
    print(result[["Symbol", "Phase", "Bull score", "Bear score", "As of"]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
