# Bernd FundingPips Swing

This is the four-hour Oracle release with private identifiers removed. Run the scanner with the weekly strategy and the funding_swing profile. The first-touch monitor is separate. Charts, simulated positions and manual review only.

Use Python 3.12 with requirements.txt, then run `python -m pytest -q` here. Run `python run_scanner.py --profile funding_swing --no-open --strategy weekly` in an isolated working copy. Keep your own environment, state, account bridge and webhook outside Git. The deployment launcher expects a sibling venv and DISCORD_WEBHOOK_URL. Configure BERND_CHANNEL_ID for first-touch verification. Use a private snapshot producer with the matching profile. Without fresh account data sizing stays unavailable.

The base configuration now includes the Swing values. The former Pro, GOAT, broad market and coin launchers have been retired. Historical research, Pine references and ledgers do not represent the live release.
