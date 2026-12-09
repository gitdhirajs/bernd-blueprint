# Bernd Blueprint Dashboard

This folder is the runnable local and Oracle version of the Bernd Blueprint scanner.
It combines market analysis, paper trading, a local dashboard, and optional Discord
notifications for a FundingPips-style $100,000 account.

## Quick start

From this folder, run:

~~~bat
scan_markets.bat daily
~~~

The launcher installs the required Python packages on first use and opens the local
dashboard at http://127.0.0.1:8765. Other launchers are available for weekly and
monthly scans.

## Main files

| File | Purpose |
|---|---|
| run_scanner.py | Fetches data, runs the strategy, saves results, and serves the dashboard. |
| BP_config.yaml | Watchlist, timeframes, risk limits, and strategy settings. |
| BP_data_fetcher.py | Downloads OHLCV and CFTC data with validation and caching. |
| BP_indicators.py | Calculates COT, valuation, seasonality, and roadmap features. |
| BP_zone_detector.py | Detects and scores supply and demand zones. |
| BP_rules_engine.py | Applies the seven-step Blueprint decision pipeline. |
| BP_paper_trader.py | Enforces account limits and simulates fills and trade management. |
| goat_hero.py | Runs the current Oracle paper-trading profile. |
| send_discord.py | Sends optional scan and signal messages. |
| goldtest/ | Replays published calls and reports bias and full-signal accuracy. |

## Account controls

The default configuration uses a $100,000 paper account with a $5,000 daily-loss
limit, a $10,000 total-loss limit, and a maximum of three open positions. Review
BP_config.yaml before changing the profile.

## Validation

~~~bat
python goldtest/run_goldtest.py
python audit_pine_to_python.py
~~~

Full-signal false positives must remain at zero before deploying a strategy change.

## Oracle deployment

The live copy is:

/home/ubuntu/azalyst-bernd/Propfirm Trading Dashboard

Deploy source files without overwriting paper-account state, scan history, or Discord
configuration.
