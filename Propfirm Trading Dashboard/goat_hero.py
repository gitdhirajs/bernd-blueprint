"""Sizing for MT5 orders suggested by the GOAT Instant HERO paper scanner."""
import json
import math
import os
from pathlib import Path
import time

SNAPSHOT = ((Path(os.environ["LOCALAPPDATA"]) / "Azalyst") if os.name == "nt"
            else Path.home() / ".config") / "goat-hero-mt5.json"
SYMBOLS = {"GC=F":"XAUUSD", "SI=F":"XAGUSD", "ES=F":"SPX500", "NQ=F":"NAS100",
           "YM=F":"US30", "BZ=F":"BRENT", "CL=F":"WTI", "^GDAXI":"GER40",
           "^N225":"JAP225", "^FTSE":"UK100"}


def snapshot():
    try:
        data = json.loads(SNAPSHOT.read_text())
        if 0 <= time.time() - data["asof"] <= 150 and data["balance"] > 0:
            return data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def watch_levels(signal):
    """Only track an untriggered entry on the correct side of the market."""
    try:
        entry, stop, mark = (float(signal[k]) for k in ("entry_price","stop_price","current_price"))
        target = float(signal["targets"][1])
        direction = {"long": 1, "short": -1}[signal["direction"]]
        order = {"limit": 1, "stop": -1}[signal["order_type"]]
        return (all(math.isfinite(x) and x > 0 for x in (entry, stop, mark, target))
                and direction*(entry-stop) > 0 and direction*(target-entry) > 0
                and order*direction*(mark-entry) > 0)
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def prior_alerts(path):
    if not path.exists():
        return set()
    # A damaged ledger must not turn the last batch into "new" alerts.
    state = json.loads(path.read_text(encoding="utf-8"))
    return set(state.get("hero_announced", []))


def budgets(data, positions):
    """Reserve both broker and outstanding paper orders. Overlap is conservative."""
    if not data or data.get("breach_seen") or data["unprotected"] or data["daily_anchor"] is None:
        return 0, 0
    bal, equity = data["balance"], data["equity"]
    planned = sum(p.risk_amount for p in positions)
    margin = sum(p.hero_margin for p in positions)
    used = max(data["reserved"],data["floating"]) + planned
    cushion = bal * .0025
    loss = min(bal*.01, min(bal,equity)-data["daily_anchor"]*.97,
               min(bal,equity)-data["total_floor"]) - cushion - used
    # Internal combined margin cap, deliberately below the firm's idea-level rule.
    available = min(data["free_margin"]*.20, min(bal,equity)*.20-data["used_margin"]) - margin
    return max(0,loss), max(0,available)


def size(signal, data, positions):
    signal.update(hero=True, lot_size=None, risk_amount=0, position_size=0)
    if not data:
        return "MT5 account snapshot unavailable or stale"
    name = signal["symbol"]
    broker = SYMBOLS.get(name, signal.get("display_name",name)) + ".x"
    spec = data["contracts"].get(broker)
    if not spec or spec["tick_age"] > 150:
        return "GOAT instrument or recent bid/ask unavailable"
    if broker in data["busy_symbols"]:
        return "Existing MT5 order or position on this instrument"
    entry,stop,mark = (float(signal[k]) for k in ("entry_price","stop_price","current_price"))
    targets = signal.get("targets") or []
    sign = 1 if signal["direction"] == "long" else -1
    if len(targets)<2 or not all(math.isfinite(v) and v>0 for v in (entry,stop,mark,*targets)):
        return "Invalid strategy levels"
    width = sign*(entry-stop)
    if width <= 0 or sign*(targets[1]-entry)<=0:
        return "Invalid stop or target direction"
    # Futures/CFD basis and delayed market-data bars make order levels unreliable
    # if their reference prices materially disagree.
    mid = (spec["bid"]+spec["ask"])/2
    if abs(mid-mark) > min(width*.25,mid*.005):
        return "MT5 quote differs materially from strategy reference"
    positions = list(positions)
    if any(p.symbol == signal["symbol"] for p in positions):
        return "Existing strategy order on this instrument"
    budget,margin = budgets(data,positions)
    pct = .00125 if signal.get("trade_context") in ("counter_trend","anticipatory") else .0025
    blackout = signal.get("calendar_blackout") or {}
    if blackout.get("in_blackout"):
        pct *= max(0, min(1,float(blackout.get("risk_multiplier",0))))
    budget = min(budget,data["balance"]*pct)
    spread = spec["ask"]-spec["bid"]
    fee = 10 if signal.get("asset_class") in ("forex","precious_metals") else 0
    unit = (width+spread)*spec["point_usd"]+fee
    # Scale margin to the larger of the entry and current quote.
    unit_margin = spec["margin"] * max(1, entry/mid)
    limit = min(budget/unit,margin/unit_margin,spec["max_lot"])
    lots = round(math.floor(limit/spec["step"])*spec["step"],8)
    if lots < spec["min_lot"]:
        return "Minimum GOAT lot exceeds available risk or margin"
    risk = math.ceil(lots*unit*100)/100
    if risk>budget:
        return "Rounded stop risk exceeds available budget"
    signal.update(lot_size=lots, broker_symbol=broker, units=lots*spec["contract"],
                  position_size=lots*spec["point_usd"], risk_amount=risk, risk_usd_actual=risk,
                  risk_usd_target=budget, hero_margin=lots*unit_margin, hero_balance=data["balance"],
                  sizing_tier="hero", spec_verified=True)
    return ""


def status(account):
    if not account:
        return "GOAT Instant HERO | MT5 snapshot unavailable. New quantities withheld."
    bal=account["balance"]
    floor=account["total_floor"]
    daily=account["daily_anchor"]
    daily_text = f"${daily*.97:,.2f}" if daily is not None else "awaiting rollover equity"
    net=account["cycle_net"]
    best=account["best_day"]
    consistency=f"{100*best/net:.1f}%" if net>0 else "pending positive net profit"
    return (f"GOAT Instant HERO | MT5 account snapshot\n"
            f"Balance ${bal:,.2f}   Equity ${account['equity']:,.2f}\n"
            f"Floating loss limit ${bal*.01:.2f}   Open losses ${account['floating']:.2f}\n"
            f"Daily floor {daily_text}   Trailing floor (observed) ${floor:,.2f}\n"
            f"Completed $25 days {account['good_days']}/6   Current day ${account['today_net']:.2f}\n"
            f"Cycle net ${net:.2f}   Best day ${best:.2f}   Consistency {consistency} (max 15%)\n"
            f"Before payout-review deductions. Refer to GOAT for final eligibility.")

