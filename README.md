# Bernd Blueprint

I use this project to turn Bernd Skorupinski’s Blueprint lessons into rules I can test against market data. I want to see which setups still qualify this week, review their charts and follow the simulated outcome before deciding whether to trade.

**[FundingPips Swing](Propfirm%20Trading%20Dashboard/README.md)** is my active paper scanner for a $5,000 challenge account. It runs on Oracle every four hours, including Saturday and Sunday. It checks 41 instruments and posts a Discord summary after every completed scan.

## What I look for

1. **Weekly direction.** I compare supply and demand zones, trend, Commitments of Traders (COT) data, valuation and seasonality. These are my coded interpretations of the lessons.
2. **Daily entry.** I review the proposed entry, stop, target, score and warnings. The four-hour schedule controls how often I check for changes. The strategy uses weekly and daily charts.
3. **Weekend updates.** I look for setups that still qualify after the COT data changes. I give newer reports priority in the review list and keep the earlier paper positions intact. A newer report can still leave the directional reading neutral.
4. **Follow-through.** I check when price first touches a published level. The monitor checks each minute, while the paper ledger uses completed hourly bars to simulate fills and exits.

A report can show **one setup for review and zero new alerts**. That means the setup is still valid under the scanner’s rules and its levels are visible again, while the original alert remains on record.

## My risk checks

The paper model allows one pending or open setup. Its normal budget is 0.25% of the account and its reduced budget is 0.125%. I only consider the verified minimum broker volume. Without fresh account data, the scanner withholds lot sizing. I review the dashboard and decide manually. The scanner places no broker orders.

## Explore the project

- [Scanner setup, timing and tests](Propfirm%20Trading%20Dashboard/README.md)
- [Swing account and risk configuration](Propfirm%20Trading%20Dashboard/BP_config_funding_swing.yaml)
- [Strategy rules](Propfirm%20Trading%20Dashboard/BP_rules_engine.py)
- [How weekend updates are displayed](Propfirm%20Trading%20Dashboard/weekend_review.py)
- [Methodology notes](methodology/) and [indicator references](indicator/)

GitHub holds the source and research. The schedule, credentials, paper ledger and alert history stay on the private deployment.
