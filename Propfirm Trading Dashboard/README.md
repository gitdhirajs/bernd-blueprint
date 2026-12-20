# FundingPips Swing · Oracle paper scanner

I use this Oracle service to review 41 instruments against my implementation of the Bernd weekly strategy. I look for daily entries, keep existing paper positions and check whether each setup qualifies again when the data changes. The four-hour interval controls scan starts. Completed hourly bars drive simulated fills and outcomes.

| Clock | Six daily starts, including weekends |
| --- | --- |
| UTC | 00:00 · 04:00 · 08:00 · 12:00 · 16:00 · 20:00 |
| India | 01:30 · 05:30 · 09:30 · 13:30 · 17:30 · 21:30 |

Discord receives a summary when each pass finishes. The scan checks symbols sequentially. The start and delivery times can differ by tens of minutes.

## Reading a result

- **Setups for review** are valid levels found on this pass, including previously announced candidates. The details include entry, stop, tracked target, score and available warnings. If a candidate stops qualifying, it drops out of the next summary.
- **New alerts** count new paper signals. A repeated setup can appear for review while this count stays zero. The delivery memory prevents duplicate standalone alerts and duplicate paper entries.
- Saturday and Sunday UTC carry a weekend heading. The scanner lists setups with newer observed COT dates first and distinguishes leg data for FX crosses. A first observation does not establish a new release. A newer date does not imply directional confirmation. A calendar filter can suppress the COT input.
- Review flags never cancel other setups. Normal expiry, fills and exits continue. The one-minute first-touch monitor keeps its checkpoint if the feed has no candles.

## Paper configuration

The scanner merges [the Swing override](BP_config_funding_swing.yaml) over [the base](BP_config.yaml). The modeled Phase 1 account starts at $5,000. Its settings include an 8% target, three trading days, a $4,500 overall floor, a 5% daily loss threshold and one pending or open setup. Normal and reduced paper risk budgets are 0.25% and 0.125%. Sizing uses only the verified broker minimum. The profile withholds size if the minimum exceeds risk or margin or the broker inputs are unavailable. The code does not route broker orders.

The Oracle scan and Discord reporting run independently of the Windows terminal. Optional fresh account and contract checks use the Windows read-only bridge. Keep the broker dashboard as the authority for actual account status.

## Test and run

Use Python 3.12 from this directory. In a clean checkout with no Discord credentials, the scan below writes local paper state and requires external market data.

```sh
python -m pip install -r requirements.txt
python -m pytest -q tests test_swing.py
python run_scanner.py --profile funding_swing --no-open --strategy weekly
python send_discord.py --dry-run
```

The [cron example](crontab.example) assumes a UTC Ubuntu host. It runs the scanner via [sessions.py](sessions.py) and [jobs.sh](jobs.sh) and runs the first-touch monitor separately. Install the contents of this directory at the path shown in the example, with an executable launcher and a Python environment in the sibling `venv` directory. Keep each job's existing lock path on upgrades. Never install two schedules for the same release.

## Private configuration

Set `DISCORD_WEBHOOK_URL`, `DISCORD_USER_ID` and `BERND_CHANNEL_ID` in the job environment. The touch monitor validates the webhook destination before delivery. Keep credentials, the account bridge and live state outside Git. Use a matching private snapshot producer for the public profile tag in [funding_swing.py](funding_swing.py). Without it the scanner withholds sizing. A scan can still finish and issue a report.

## Source and validation

The public release omits private identifiers and retired profiles. The merged configuration matches the active Oracle settings checked on 20 December 2026 UTC. The former Pro, GOAT, broad market and coin launchers have been retired. Historical research, Pine references and ledgers are separate from the live release.

A separate spot check of the monthly NQ case dated 2 January 2024 returned long against a neutral reference in both the earlier GitHub engine and the Oracle engine. The full historical benchmark was not rerun. The calendar module warns that central bank and CPI data need review for 2027.

Preserve the paper ledger, scan history, delivery records and first-touch checkpoints on upgrades. The public code is a source snapshot. GitHub does not start or reschedule the Oracle service.
