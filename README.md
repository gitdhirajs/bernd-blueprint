# Bernd Blueprint Trading System

An auditable Python scanner and paper trader based on Bernd Skorupinski's Blueprint
methodology. It evaluates markets for a FundingPips-style $100,000 challenge account
and applies risk limits before accepting a simulated trade.

## How a signal is made

1. Select the market and strategy timeframe.
2. Detect higher-timeframe supply and demand zones.
3. Confirm COT, valuation, seasonality, and roadmap context.
4. Build a bullish, bearish, or hold bias.
5. Score the zone against the Blueprint qualifiers.
6. Wait for price arrival and an approved entry pattern.
7. Size and manage the trade under the account rules.

The system separates directional bias from executable entries. A market can have a
valid thesis without producing a trade until the zone and trigger conditions are met.

## Project layout

| Area | Purpose |
|---|---|
| methodology/ | Canonical Blueprint rules and seven-step process. |
| Propfirm Trading Dashboard/ | Scanner, dashboard, paper account, Discord delivery, and tests. |
| pinescript/ and 04_Pine_Script_Indicators/ | TradingView reference indicators. |
| goldtest/ | Replay harness for published calls and safety metrics. |
| research/ and archive/ | Supporting analysis and historical audit material. |

## Key components

| Component | Responsibility |
|---|---|
| BP_config.yaml | Watchlist, timeframes, risk limits, and strategy settings. |
| BP_data_fetcher.py | Downloads and validates market and CFTC data. |
| BP_indicators.py | Calculates COT, valuation, and seasonality features. |
| BP_zone_detector.py | Finds and scores supply and demand zones. |
| BP_rules_engine.py | Applies the Blueprint decision pipeline and safety gates. |
| BP_paper_trader.py | Simulates fills, stops, targets, position sizing, and account state. |
| run_scanner.py | Runs scans, persists results, and serves the dashboard. |
| goat_hero.py | Runs the current Oracle paper-trading profile. |
| send_discord.py | Publishes scan summaries and new-signal alerts. |

## Run locally

From Propfirm Trading Dashboard:

~~~bat
scan_markets.bat daily
~~~

The launcher installs the Python dependencies on first use and opens the dashboard
at http://127.0.0.1:8765. Paper-account state and scan history are stored beside the
runner; keep those files when resuming a live profile.

## Validate

~~~bat
python goldtest/run_goldtest.py
python audit_pine_to_python.py
~~~

The most important safety metric is full-signal false positives. A deployment should
not be promoted while that metric is above zero.

## Oracle Cloud

The verified Oracle deployment runs the same core strategy code from:

/home/ubuntu/azalyst-bernd/Propfirm Trading Dashboard

Keep runtime state separate from source code, and update the matching methodology
page whenever a rule or indicator changes.
