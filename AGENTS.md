# Bernd Blueprint maintenance

Read the [project overview](README.md), [Swing setup](Propfirm%20Trading%20Dashboard/README.md) and [recovery guide](RECOVERY.md) before changing the deployment. Oracle runs the four-hour paper scanner and the one-minute touch monitor. GitHub hosts the source.

Keep the risk and trend checks, read-only broker boundary, weekend review behavior and Discord deduplication intact. Test in a clean copy without real credentials or delivery. Run `python -m pytest -q tests test_swing.py` from the dashboard. Distinguish historical benchmarks from current test results.

Keep credentials, personal configuration and live state private. Preserve study files, Pine indicators, reference scripts and historical data on the owner's machine. Never replace a live ledger with test data.
