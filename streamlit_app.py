"""Read the scheduled daily scan results. No unsupported claim of live NSE execution."""
from pathlib import Path
import json
from datetime import date
from zoneinfo import ZoneInfo
from datetime import datetime
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Wyckoff NIFTY 500 Screener", page_icon="📊", layout="wide")
st.title("Wyckoff | NIFTY 500 Daily Screener")
st.caption("After-close technical scan • heuristic candidates, not buy/sell recommendations • prices can be delayed")

scan_file = ROOT / "data" / "latest.csv"
meta_file = ROOT / "data" / "metadata.json"
if not scan_file.exists() or not meta_file.exists():
    st.warning("No scan snapshot is stored yet. In your GitHub repository, run Actions → Daily Wyckoff Scan → Run workflow; refresh this page once it completes.")
    st.markdown("[TradingView Pine Screener](https://www.tradingview.com/pine-screener/)")
    st.stop()

df = pd.read_csv(scan_file)
meta = json.loads(meta_file.read_text(encoding="utf-8"))
if df.empty:
    st.error("The last scan returned no stocks; check the workflow logs.")
    st.stop()

latest = date.fromisoformat(meta["latest_bar_date"])
today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
if (today - latest).days > 4:
    st.error(f"STALE MARKET DATA: latest price bar {latest}, today {today}. Verify scanner health before using these signals.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Stocks analyzed", f"{meta['analyzed_count']:,} / {meta['universe_count']:,}")
c2.metric("Latest data session", str(latest))
c3.metric("Potential accumulation", f"{(df['Phase code'] > 0).sum():,}")
c4.metric("NIFTY 50 weekly trend", meta.get("benchmark_weekly_trend", "Unknown"))
st.caption(f"Scan started: {meta['run_at_ist']} (Asia/Kolkata) | Universe source: {meta['constituent_source']} | Relative strength benchmark: {meta['benchmark']} | Missing symbols: {meta['failed_count']}")

with st.sidebar:
    st.header("Filters")
    direction = st.selectbox("Bias", ["All", "Bullish / accumulation", "Bearish / distribution", "Unclassified"])
    min_score = st.slider("Minimum directional score", 0, 100, 35, 5)
    trend = st.multiselect("Confirmed weekly trend", ["Up", "Down", "Sideways", "Neutral"], default=["Up", "Down", "Sideways", "Neutral"])
    event = st.selectbox("Event on last bar", ["Any"] + sorted(df["Event today"].dropna().unique().tolist()))
    find = st.text_input("Symbol search", "").strip().upper()
    st.markdown("**Phase codes:** +4 SOS/markup; +3 spring; +2 candidate base; +1 SC. Negative values are their bearish analogues. Zero = unclassified.")

filtered = df.copy()
score_col = "Bull score"
if direction == "Bullish / accumulation":
    filtered = filtered[filtered["Phase code"] > 0]; score_col = "Bull score"
elif direction == "Bearish / distribution":
    filtered = filtered[filtered["Phase code"] < 0]; score_col = "Bear score"
elif direction == "Unclassified":
    filtered = filtered[filtered["Phase code"] == 0]
    score_col = "Bull score"
if direction == "All":
    filtered = filtered.assign(**{"Highest score": filtered[["Bull score", "Bear score"]].max(axis=1)})
    score_col = "Highest score"
filtered = filtered[(filtered[score_col] >= min_score) & filtered["Weekly trend"].isin(trend)]
if event != "Any": filtered = filtered[filtered["Event today"] == event]
if find: filtered = filtered[filtered["Symbol"].str.contains(find, regex=False)]
filtered = filtered.sort_values(score_col, ascending=False)

st.subheader(f"Filtered results: {len(filtered):,}")
cols = ["Symbol", "As of", "Close", "Phase", "Weekly trend", "Event today", "Bull score", "Bear score", "Buying tests", "Selling tests", "Relative volume", "Relative strength %", "Support", "Resistance", "Indicative bull target", "Indicative bear target", "Indicative bullish R:R", "Indicative bearish R:R"]
st.dataframe(filtered[cols], width="stretch", hide_index=True, height=520)
st.download_button("Download filtered CSV", filtered.to_csv(index=False).encode("utf-8"), file_name=f"wyckoff_screen_{latest}.csv", mime="text/csv")

st.divider()
choice = st.selectbox("Inspect one stock's technical tests", filtered["Symbol"].tolist() if not filtered.empty else df["Symbol"].tolist())
if choice:
    record = df.loc[df["Symbol"] == choice].iloc[0]
    left, right = st.columns(2)
    with left:
        st.markdown(f"**{choice} — Buying tests**")
        for item in record["Buy tests detail"].split(" | "):
            st.text(item)
    with right:
        st.markdown(f"**{choice} — Selling tests**")
        for item in record["Sell tests detail"].split(" | "):
            st.text(item)
    st.markdown(f"[Open {choice} chart on TradingView]({record['TradingView chart']})")

with st.expander("Methods, limitations and target calculation"):
    st.markdown("""
    The model uses rolling 65-session high/low boundaries, a 14-session ATR width check, a pre-range trend,
    relative volume, price recoveries/breakdowns, weekly EMA confirmation and 63-session relative return against NIFTY 50.
    Spring/UTAD, SOS/SOW, PS/PSY, climax and tests are **heuristic pattern recognizers**; an inferred Phase B is not proof
    of institutional accumulation or distribution. Some schematics may not produce any qualifying automated signal.

    **Nine tests:** Tests 2–9 are approximate checks. Test 1 (prior upside/downside P&F objective reached) is always
    **Unverified** and never gets a passing point, because correctly identifying the preceding P&F cause needs historical
    range selection. The original tests also involve discretionary comparative strength, trendlines and risk analysis.

    **P&F targets:** Fixed 1% box size, three-box reversal and close-only columns across the latest 65 sessions;
    illustrative objective = boundary +/- (number of P&F columns x box size x 3). These are *not* exact Wyckoff
    horizontal-count objectives. Indicative R:R assumes range support/resistance as a stop reference, without slippage,
    brokerage, liquidity constraints or invalidation rules. Use dedicated P&F charts for trading decisions.

    **Refresh:** A GitHub Actions workflow downloads market data after India's normal exchange close on weekdays.
    NSE holidays, vendor latency, Yahoo coverage and workflow delays can prevent a new session's snapshot. The data
    timestamp and missing-symbol count must be reviewed. Scheduled cloud jobs are not guaranteed to fire exactly on time.
    """)
