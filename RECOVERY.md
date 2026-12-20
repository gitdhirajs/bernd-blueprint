# Recovering FundingPips Swing

The [dashboard directory](Propfirm%20Trading%20Dashboard/) contains the Oracle scanner, Discord sender, chart renderer, first-touch monitor, configuration, tests and an example schedule. The [TradingView scripts](indicator/) run separately. You can scan without installing them on the server.

## Start on a replacement host

1. Keep the scheduler disabled. Check whether the previous host is still sending alerts.
2. Use Python 3.12 on Ubuntu. The example below assumes the same directory layout as the [cron example](Propfirm%20Trading%20Dashboard/crontab.example). Start in a clean checkout with no credentials.
3. If you have a private deployment snapshot, test its matching code and dependency versions in a separate staging directory. Keep its private profile and account bridge together. Avoid overwriting a newer ledger or mixing public and private settings.

```sh
base="$HOME/azalyst-bernd"
release="$base/funding-swing-20261216"
test ! -e "$release" || exit 1
mkdir -p "$base"
cp -R 'Propfirm Trading Dashboard' "$release"
python3.12 -m venv "$base/venv"
cd "$release" || exit 1
chmod 700 jobs.sh
../venv/bin/python -m pip install -r requirements.txt
../venv/bin/python -m pytest -q tests test_swing.py
```

## Before enabling alerts

- Restore a consistent private snapshot of the Swing paper ledger, history, latest results, Discord delivery state and `swing_touches/` checkpoints. Without these the scanner cannot reconstruct the previous paper positions or reliably suppress repeat alerts.
- Configure the private Discord environment described in the [setup guide](Propfirm%20Trading%20Dashboard/README.md). Keep credentials out of Git. Reconnect the read-only Windows bridge to the new host if sizing is needed. Wait for fresh data.
- Verify a dry run with delivery disabled. Confirm the correct symbol count, paper positions and alert state.
- Once only one host can send, merge the two Swing entries into the existing UTC schedule. Preserve unrelated jobs. Check the next completed summary and the one-minute monitor logs. Never run two copies against the same Discord destination.
