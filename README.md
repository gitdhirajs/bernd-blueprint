# Azalyst Bernd Blueprint Trading System

This repository is the executable research and paper-trading implementation of Bernd Skorupinski's Blueprint methodology. It turns the methodology into a conservative, auditable scanner for a FundingPips-style $100,000 challenge account.

The system is intentionally selective. A directional thesis is not automatically an entry: the scanner must also find a valid supply or demand zone, pass the decision matrix, and satisfy the entry trigger. The paper trader then applies the account's daily-loss, total-loss, and open-position limits before accepting a trade.

## Current live version

The Oracle deployment runs the same core code as the local `Propfirm Trading Dashboard/` copy. The verified live-code set is:

| Component | Clear task name |
|---|---|
| `BP_config.yaml` | Watchlist, asset classes, risk limits, and strategy settings |
| `BP_data_fetcher.py` | Download OHLCV and CFTC data with validation and caching |
| `BP_indicators.py` | Calculate COT, Valuation, Seasonality, and related fundamentals |
| `BP_zone_detector.py` | Find and score supply/demand zones and their qualifiers |
| `BP_rules_engine.py` | Apply Bernd's seven-step decision pipeline and safety gates |
| `BP_paper_trader.py` | Simulate fills, stops, targets, risk, and account state |
| `run_scanner.py` | Orchestrate scans, persist results, and serve the dashboard |
| `send_discord.py` | Publish scan summaries and new-signal notifications |
| `goat_hero.py` | Run the current live paper-trading profile and delivery flow |
| `BP_calendar.py` | Apply holiday and high-impact news windows |
| `BP_patterns.py` | Recognize the entry candle patterns used by the trigger stage |
| `BP_position_sizer.py` | Convert account risk into position size and stop distance |
| `BP_roadmap.py` | Supply the presidential and sannial cycle overlay |

Core hashes for `BP_rules_engine.py`, `run_scanner.py`, `BP_paper_trader.py`, and `send_discord.py` match the Oracle copy checked on 2026-12-09. Runtime state files are deliberately separate from source code and must be preserved during deployments.

## Strategy flow

1. **Market selection** reads the configured watchlist and asset-class routing.
2. **Higher-timeframe analysis** detects zones, measures location, and identifies trend.
3. **Fundamental confirmation** combines the asset's COT group, Valuation references, Seasonality, and roadmap context.
4. **Bias synthesis** produces bullish, bearish, or hold while enforcing the Valuation and trend safety gates.
5. **Zone qualification** scores the six Blueprint qualifiers and rejects weak or consumed zones.
6. **Entry trigger** checks arrival and the approved candle pattern before creating a signal.
7. **Trade management** sends the candidate through risk sizing and FundingPips guardrails.

The goldtest harness measures both stages separately. `bias_only_match` tests the analytical thesis. `bias_match` tests a complete executable signal. The safety metric is full-signal false positives: it must remain zero.

## Project layout

- `methodology/` is the canonical rule book: zone detection, qualifiers, fundamentals, entry triggers, management, and the seven-step process.
- `Propfirm Trading Dashboard/` is the runnable local and Oracle deployment, including scanner, dashboard, paper account, state, and tests.
- `pinescript/` and `04_Pine_Script_Indicators/` contain the reference indicator source used to keep Python calculations aligned with TradingView.
- `_audit_ftw_vision/`, `research/`, and `archive/` contain evidence, replay fixtures, and historical audit notes. They are reference material, not live runtime state.

## Run and validate

From `Propfirm Trading Dashboard/`:

```bat
scan_markets.bat weekly
python goldtest/run_goldtest.py
python audit_pine_to_python.py
```

Use `scan_daily.bat`, `scan_weekly.bat`, or `scan_monthly.bat` when you want a fixed timeframe. The scan persists its paper account and history in JSON files beside the runner; do not delete those files while the live profile is running.

## Naming and maintenance

The filenames above are stable service interfaces, so they should not be renamed casually. The table gives each file a clear task name without breaking imports, batch launchers, or the Oracle service. If a component changes, update its matching methodology page and run the goldtest before deploying.
