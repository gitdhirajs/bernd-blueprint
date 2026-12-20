# TradingView indicators

I use these four Pine scripts to compare market positioning, relative valuation and seasonal patterns with the Python scanner. Each script can be opened separately in TradingView. The scanner computes its own values on Oracle.

| Indicator | How I use it |
| --- | --- |
| [COT position indices](COT%20Pos%20Indices.pine) | Compare commercial, non-commercial and nonreportable positioning over 26 weeks. The historical extreme window is 156 weeks. |
| [COT net](COT%20Net.pine) | Compare net contract counts. Add two panes and select commercials in one and fund managers in the other. |
| [Valuation](CampusValuationTool.pine) | For FX, compare against ZB1!, GC1! and DXY with a 10-bar rate of change and 100-bar rescaling. Reference thresholds are ±75. |
| [Seasonality](Seasonality%20Index%20-%20v4.pine) | Plot a seasonal projection using five years of history and 45 forward bars by default. The projection is an approximation. |

I keep the [earlier versions](_originals_for_comparison/) for comparison. All four scripts compiled in TradingView during the August 2026 check. I still need to verify numerical agreement.

## Checks before comparing results

- The position index uses a scale from −20 to 120. The 0 and 100 lines are internal reference levels. Check the Python profile's configured scale before comparing percentages.
- The weekly GC1! commercial index check for 24 October 2022 gave 85.10% in the reference and 99.14% in replay. The OHLC values also differed. Check bar alignment and the contract series before drawing a conclusion.
- The AAPL chart comparison used 13 bars for rate of change. The Python configuration specifies 30. The seasonal projection and lookback settings can also differ.
