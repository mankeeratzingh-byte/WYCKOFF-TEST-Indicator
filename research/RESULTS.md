# Entry-method research (2026-12-18)

Data: Yahoo Finance hourly bars: NIFTY spot (^NSEI, Jan 2024 – Dec 2026), NYMEX crude (CL=F) and
natural gas (NG=F) (Jul 2024 – Dec 2026) as proxies for NIFTY futures and MCX CRUDEOIL / NATURALGAS.
Method: variants chosen on the first 60% of dates, judged on the last 40%. Results in R (1R = initial risk).

| Method | Script | Verdict |
|---|---|---|
| MA crossover + filters (current Sahi indicator) | `run_filters.py`, `run_structure.py`, `run_tradeoff.py` | No edge. Filters cut signals but lost on later data. |
| NIFTY opening-range breakout, 1h range, stop at range midpoint, hold to close | `new_entries.py` | Real raw edge (+0.125R/trade, t = 2.25, 394 trades) that **costs erase**: ~0R at 10 points round trip. |
| Crude: trade the EIA report hour | `new_entries.py` | Overfit: +0.37R earlier, −0.31R later. Rejected. |
| Natural gas: fade the MCX-hours overnight gap | `new_entries.py` | Lost on earlier data in every variant. Rejected. |

| Donchian trend breakout, daily (100/50, 2 ATR stop, 200 MA) | `donchian.py` | **Only robust result.** All 28 variants positive on later data; +0.50R/trade, 25% win, avg win ~5R, PF 1.63 (63 later trades, t ~1.1). Crude and NIFTY positive in both periods; natural gas ~0 (UNG) to negative (NG=F). Coded as `Donchian_Trend_Breakout_Sahi.pine`. |
| Donchian R:R: stops/exits | `donchian_rr.py` | Tighter stop, BE at 2R, half off at 2R, chandelier, tighten after 3R: none beat 2 ATR + 50-bar channel on later data. Half off at 2R: +0.50R -> +0.19R. |
| Donchian R:R: risk-neutral pyramid | `donchian_pyramid.py` | 1 add at +1R, stop to first entry: +0.55/+0.50R -> +0.97/+0.97R (earlier/later), PF 2.07, max DD 21R, win 18%. Natural gas worse. Coded (default 1 add). |

NIFTY ORB detail (stop at range midpoint, entries until 11:15):
- Cost sensitivity: 0 pts +0.125R, 5 pts +0.061R, 10 pts −0.002R, 15 pts −0.066R per trade.
- By year at 10 pts: 2024 −0.07R, 2025 +0.09R, 2026 −0.02R. Shorts +0.07R, longs −0.07R (a split, not a rule).
- Max drawdown 23R, worst losing streak 10.
- A wider stop (full range) lowers cost per R but lowers the edge just as much.

Limits: hourly bars only (Yahoo keeps 60 days of 15-minute data), spot not futures, NYMEX not MCX,
continuous-futures roll gaps filtered only by a 3-ATR cap, holiday-week EIA dates ignored.
