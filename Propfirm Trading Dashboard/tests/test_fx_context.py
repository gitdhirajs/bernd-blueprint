"""Seasonality must be observational across every FX pair and the full scanner."""
import itertools
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest
import yaml

import BP_rules_engine as rules
import run_scanner
import send_discord
from test_engine_zones_signal import ENGINE_CFG, _Cal, _with_live

CFG = yaml.safe_load(Path(__file__).resolve().parents[1].joinpath("BP_config.yaml").read_text(encoding="utf8"))
FX = [row for row in CFG["watchlist"] if row["asset_class"] == "forex"]
READINGS = ("bullish", "bearish", "neutral")


def test_fx_coverage():
    assert len({s["symbol"] for s in FX}) == 28


@pytest.mark.parametrize("row", FX, ids=lambda row: row["name"])
def test_fx_invariant(row):
    engine = rules.RulesEngine(CFG)
    outcomes = set()
    for loc, cot, val, trend, at_zone in itertools.product(
            READINGS, READINGS, READINGS, ("uptrend", "downtrend", "sideways"), (False, True)):
        results = set()
        for season in READINGS:
            inputs = dict(location=loc, cot=cot, cot_strength="normal", valuation=val,
                          trend=trend, seasonality=season, constituent="neutral")
            results.add(engine._bias_consensus(inputs, "weekly", asset_class="forex",
                        symbol=row["symbol"], at_zone=at_zone, zone_composite=8))
            assert inputs["seasonality"] == season
        assert len(results) == 1, (inputs, results)
        outcomes.update(results)
    assert outcomes == {"bullish", "bearish", "hold"}


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("watch", [True, False])
def test_previews(monkeypatch, direction, watch):
    monkeypatch.setattr(send_discord, "draw_chart", None)
    for row in FX:
        for value in (*READINGS, "unavailable"):
            sig = dict(symbol=row["symbol"], display_name=row["name"], direction=direction,
                       order_type="limit", entry_price=1.15, current_price=1.16, stop_price=1.14,
                       targets=[1.16, 1.17], hero_watch=watch, hero=True, paper_trade_id="example",
                       asset_class="forex", fx_seasonality_context=value)
            if direction == "short":
                sig.update(stop_price=1.16, current_price=1.14, targets=[1.14, 1.13])
            scan = {"scan_time": "2026-12-16T15:22:00+00:00", "signals": [sig]}
            msg = send_discord.build_signals_messages(scan, [sig])[0]["content"]
            assert msg.count("FX seasonality") == 1 and "context only" in msg
            assert value.upper() in msg and "truncated" not in msg
            assert len(msg) <= send_discord.DISCORD_MSG_LIMIT
            if value in ("bullish", "bearish"):
                match = (value == "bullish") == (direction == "long")
                assert ("ALIGNED" if match else "CONFLICT - review") in msg
            else:
                assert "ALIGNED" not in msg and "CONFLICT" not in msg
            if watch:
                assert "WATCH ONLY" in msg and "[TAKE]" not in msg
            else:
                skipped = send_discord._format_signal_block(dict(sig, paper_trade_id=None), 0)
                assert "no new paper order" in skipped and "[TAKE]" not in skipped
                assert "FX seasonality" in skipped and value.upper() in skipped
            del sig["fx_seasonality_context"]
            assert "FX seasonality" not in send_discord._format_signal_block(sig, 0)


def test_seven_step_and_roadmap(monkeypatch):
    engine = rules.RulesEngine(ENGINE_CFG)
    monkeypatch.setattr(rules, "get_calendar", lambda: _Cal())
    monkeypatch.setattr(engine, "_analyze_htf", lambda *a, **kw: dict(
        location="bullish", trend="uptrend", location_pct=20.0,
        location_source="zones", in_equilibrium=False))
    df = _with_live(102.5)
    fetch = Mock()
    fetch.fetch_multi_timeframe.return_value = {"1wk": df, "1d": df}
    fetch.fetch_cot_data.return_value = fetch.fetch_ohlcv.return_value = pd.DataFrame()
    fetch.fetch_seasonality_reference.return_value = df
    monkeypatch.setattr(engine.seasonality, "calculate_multi", lambda *a, **kw: {10: pd.DataFrame(
        {"bin": [1], "seasonal_value": [1.0]})})
    monkeypatch.setattr(engine.seasonality, "get_current_bin", lambda *a, **kw: 1)
    orders = []
    for reading in (*READINGS, "unavailable"):
        if reading == "unavailable":
            fetch.fetch_seasonality_reference.side_effect = TimeoutError("simulated")
        monkeypatch.setattr(engine.seasonality, "get_bias_multi", lambda *a, **kw: reading)
        signal = run_scanner.scan_symbol(FX[0], fetch, engine, "1wk", "1d", "weekly")["signal"]
        assert signal and signal["fx_seasonality_context"] == reading
        assert signal["bias_consensus"]["seasonality"] == "neutral"
        assert signal["roadmap"]["components"]["seasonality"] == "neutral"
        orders.append(tuple(signal[k] for k in ("direction", "entry_price", "stop_price",
                            "targets", "position_size", "risk_amount", "setup_key", "roadmap_aligned")))
    assert all(order == orders[0] for order in orders)
    with pytest.raises(TimeoutError):
        run_scanner.scan_symbol(dict(symbol="GC=F", name="Gold", asset_class="precious_metals"),
                                fetch, engine, "1wk", "1d", "weekly")
