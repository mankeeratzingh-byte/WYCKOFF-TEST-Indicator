# Wyckoff Phase Mapper and NIFTY 500 Daily Screener

Two separate tools: TradingView Pine Script overlay (also usable as a Pine Screener indicator) and an after-market NIFTY 500 screening web app.

## A. TradingView indicator
1. Go to https://www.tradingview.com/chart/ and open Pine Editor.
2. Paste the contents of `Wyckoff_Phase_Indicator.pine` in a **new** Pine v6 indicator.
3. Save and Add to chart; use 1D candles for daily signals.
4. Green labels: PS, SC, ST, spring (SPR), SOS, LPS. Red labels: PSY, BC, ST, UTAD, SOW and LPSY. The panel is a candidate classification, not proof of institution behavior.
5. The script plots numerical Phase code, Bullish score, Bearish score and event flags to the data window for use in the Pine Screener.

**Pine Screener link:** https://www.tradingview.com/pine-screener/

Select a NIFTY 500 index source (if exposed in your TradingView account) or create a watchlist, then add your saved script as the indicator. Select Daily timeframe and filter by `SCREEN | Phase code > 0`, `SCREEN | Bullish score >= 55`, or `SCREEN | SOS today = 1`. Reverse the signs for distribution. **Rescan on trading days** to get fresh readings. TradingView availability/access depend on plan and provider; the script itself cannot pre-create a shareable personal screen URL.

**Why screener values can differ from your chart (per TradingView's Pine Screener documentation):**
- The screener calculates on only the **last 500 bars** of the selected timeframe. This script carries state across bars with `var` (climax lows, AR flags, breakout boundaries) and reads up to ~95 bars back, so its readings on the screener can differ from a chart that loads years of history. To see on your chart what the screener sees, use standard candles, turn off extended hours, and temporarily add `calc_bars_count = 500` to the `indicator()` line.
- Event flags require `barstate.isconfirmed`, so a bar still forming never sets them. Scan after the session closes.
- Results are a snapshot of when the scan ran; they do not update until you rescan.
- Tables (the status panel) are not shown in the screener; only the `SCREEN | ...` plots are usable as columns or filters.

The Pine overlay shows rolling boundaries. It is deliberately lightweight for compilation. Its scores do not match Python 9-test proxy scores exactly.

## A2. Sahi indicator (SahiScript)
Use `Wyckoff_Phase_Indicator_Sahi.pine` on Sahi (web.sahi.com). SahiScript accepts Pine v6 syntax; the port was checked against the offline SahiScript reference in `docs/sahiscript/`. It has not been run on Sahi yet, so load it once and confirm it compiles.

Differences from the TradingView version:
- **No alerts.** SahiScript does not support alerts yet, so the `alertcondition()` calls are removed. Spring/SOS bars are shaded green and UTAD/SOW bars red, and the panel has a **Last event** row (event + bars ago).
- **No screener.** Sahi has no Pine Screener; the numeric outputs are renamed `DATA | ...` and show only in the data window.
- **Benchmark picker.** The benchmark uses Sahi's symbol search (`input.symbol`). The default `NSE:NIFTY` is TradingView's name; if the panel says "Benchmark unavailable: check symbol", pick the NIFTY 50 index in the indicator settings.

## A3. MA Confirmation + Risk:Reward (Sahi) — NIFTY / CRUDEOIL / NATURALGAS futures
File: `MA_Confirmation_RR_Sahi.pine`. Paste it into Sahi's script editor. It has not been compiled on Sahi yet.

- **18 moving averages** for the fast, slow and trend lines: SMA, EMA, DEMA, TEMA, WMA, VWMA, HMA, EHMA, RMA/SMMA, ALMA, LSMA, TMA, ZLEMA, T3, KAMA, McGinley, JMA, VIDYA. JMA uses the widely published open approximation; Jurik's original is proprietary, so values will not match commercial JMA exactly.
- **BUY** = fast MA crosses above slow MA, confirmed (each filter can be switched off) by: close above a rising trend MA, ADX ≥ 20 with +DI > −DI, RSI between 50 and 70, optional volume above average. **SELL** is the mirror image. Signals use closed bars only.
- **Entry** = close of the signal bar. **Stop** = ATR × 1.5 or swing low/high + buffer. **TP1** = 1R (stop then moves to break-even), **TP2** = 2R (final). **Exit** = stop, TP2, an opposite signal (reverses the position), or optionally a close back across the slow MA. If one bar touches both stop and target, the stop is counted first.
- **Drawing:** a green reward box (entry→TP2) and a red risk box (entry→stop), with entry/SL/TP lines and a label giving prices, risk in points and R:R. Exits are labelled with the result in R.
- **Panel:** which conditions pass on the current bar, the open position, and stats for closed trades on the loaded bars (count, win %, net R, average R, profit factor). These stats exclude brokerage and slippage.
- Sahi does not give scripts the contract size (`syminfo.pointvalue` is `na`). Set **Rupees per 1 point per lot** yourself (CRUDEOIL 100, NATURALGAS 1250, NIFTY = current NSE lot size) to see risk in rupees.

## A4. Donchian Trend Breakout + R:R (Sahi) — daily CRUDEOIL / NIFTY
File: `Donchian_Trend_Breakout_Sahi.pine`. Use on **daily** bars. Not yet compiled on Sahi.

- **BUY** on a close above the 100-bar high (above the 200 MA); **SELL** on a close below the 100-bar low (below the 200 MA). Entry at the close.
- **Stop** 2 × ATR(20) = 1R, fixed. **Exit** on a close beyond the 50-bar channel, or at the stop. No fixed target: 2R/3R lines are drawn for reference, and the red risk box and green 2R box show R:R on the chart.
- Panel: position, stop and exit level, open R, next breakout levels, closed-trade stats in R. Optional lot calculator (Rs per point per lot + max Rs risk).
- **Pyramid (default on, 1 add):** at +1R add one more unit (same lot count) and move the stop for all units to the first entry, so total risk stays ≈1R. Tested on the later 40% of data: +0.50R → +0.97R per trade, avg win/avg loss 4.8 → 9.4, but win rate 25% → 18%, max drawdown 13.8R → 21.2R, worst trade ≈ −2R on gaps. **Set adds to 0 on NATURALGAS** (it got worse). Tighter stops, break-even moves, half-off at 2R and trailing stops did not beat the base (`research/donchian_rr.py`).
- Backtest (`research/donchian.py`): all 28 variants profitable on the later 40% of data; defaults +0.50R/trade, 25% win, avg win ≈5R, PF 1.63 on 63 later trades. Not statistically significant alone. Natural gas tested weakest.

## B. Automatically updated Streamlit stock screener

This project uses daily Yahoo Finance OHLCV data and fetches the current NIFTY 500 symbol list from NSE Indices. If that fails it attempts an alternate live-maintained public index list. It does **not** silently replace 500 symbols with a partial list. `symbols_override.csv` with one column named `Symbol` can override index membership for your own universe.

### Local start
```bash
pip install -r requirements.txt
python daily_scan.py
streamlit run streamlit_app.py
```
Then open the local URL reported by Streamlit (normally `http://localhost:8501`).

### Public / private website link
1. Push this repository to GitHub (the workflow must stay at `.github/workflows/daily_wyckoff.yml`, otherwise GitHub never runs it). The workflow uses 13:00 UTC on weekdays = **18:30 IST**.
2. In GitHub: Actions > Daily Wyckoff Scan > Run workflow. The job downloads NIFTY 500 data and commits `data/latest.csv` and `data/metadata.json`. Enable actions and allow workflow write permission where required.
3. Open https://share.streamlit.io/ → Create app, connect your GitHub repository, choose `streamlit_app.py` as the entrypoint and deploy.
4. Streamlit assigns a permanent `*.streamlit.app` link. That is your own daily-updated screener link. Choose private deployment settings if desired. The link cannot be issued from these files without deploying them to your account.

**Important:** GitHub Actions scheduled runs can be delayed, disabled after repo inactivity, or fail from data-source rate limiting. The screener displays coverage counts, last data date and a stale-data warning. A workflow failure preserves the last good snapshot; the report is not a live feed. Paid, exchange-licensed data is preferable for production trading.

## Signals and disclosure

- **Possible accumulation:** prior decline, range width ≤16 ATR, support tests/volume, then spring or high-volume SOS.
- **Possible distribution:** prior advance, equivalent supply tests, UTAD or SOW.
- **PS/SC/AR/ST and PSY/BC/AR/ST:** observed as approximate pressure / climax / recovery / retest patterns. These events can occur more than once.
- **Nine Tests:** the first test (previous P&F target achieved) is always unverified. Other tests use explicit volume, trend, benchmark, swing and base proxies. Test counts are not probabilities.
- **P&F:** engine constructs close-only 1% box, 3-box-reversal columns and a rough target. It is **not** textbook Wyckoff horizontal counting. Do not use the target without verifying the chart and selecting the count line.
- **No backtest, performance promise, brokerage integration or automated order execution included.**
