# SahiScript documentation (offline copy)

- Source: https://web.sahi.com/static/sahiscript-documentation.html
- Downloaded: 2026-12-18
- `sahiscript-documentation.html` + `sahiscript.css` + `sahiscript-*.js`: the page as served (open the HTML locally; site icons are not included).
- `sahiscript-documentation.txt`: plain-text extraction for searching (`grep -n "request.security" sahiscript-documentation.txt`).

This is a snapshot. The live page and its release notes change; re-download before relying on "not supported" lists.

## Notes for `Wyckoff_Phase_Indicator.pine` (as of this snapshot)
- SahiScript accepts Pine v6 syntax; `//@version=6` is optional.
- Supported and used by the script: `request.security` (with `lookahead`, `ignore_invalid_symbol`), `table.*`, `plot`/`plotshape`, `ta.*`, `barstate.isconfirmed`, `timeframe.isdaily`.
- **Alerts are not available yet** ("Strategies, libraries and alerts are recognised by the language but are not available yet"), so the four `alertcondition()` calls will not fire on Sahi.
- `display.pine_screener` is accepted but nothing in the Sahi app reads it: there is no Pine Screener equivalent, so the `SCREEN | ...` plots only show in the data window.
- `max_bars_back` is ignored (engine sizes history itself).
- Benchmark symbol `NSE:NIFTY` follows TradingView naming; the Sahi docs only show stock examples (`NSE:INFY`). Check the index symbol in Sahi's symbol search.
