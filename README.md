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

The Pine overlay shows rolling boundaries. It is deliberately lightweight for compilation. Its scores do not match Python 9-test proxy scores exactly.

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
1. Upload the entire folder's files, **including `.github/workflows/daily_wyckoff.yml`**, to a GitHub repository. The workflow uses 13:00 UTC on weekdays = **18:30 IST**.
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
