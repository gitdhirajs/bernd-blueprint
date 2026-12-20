"""FundingPips $5k Swing paper signals. Cannot send or modify MT5 orders."""
from pathlib import Path
import json
import time
import math
import os
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import yaml

ROOT=Path(__file__).resolve().parent
PROFILE=yaml.safe_load((ROOT/"BP_config_funding_swing.yaml").read_bytes())
RISK=PROFILE["risk"]
FIRM=PROFILE["prop_firm"]
SIZE=FIRM["account_size"]
TOTAL=SIZE-FIRM["max_total_loss_usd"]
TARGET=SIZE*(1+FIRM["profit_target_pct"]/100)
SNAPSHOT=Path.home()/".config"/"fp-swing-mt5.json"
REQUEST=SNAPSHOT.with_suffix(".request")
LEVERAGE={"forex":30,"precious_metals":5,"energies":5,"equity_indices":5,"crypto":1}

def platform_day(now):
    return (now.astimezone(ZoneInfo("America/New_York"))+timedelta(hours=7)).date().isoformat()

def daily_floor(anchor):
    return math.ceil(anchor*(1-FIRM['daily_loss_pct']/100)*100-1e-8)/100

def snapshot():
    try:
        d=json.loads(SNAPSHOT.read_bytes())
        t=time.time()
        if (d.get("profile")=="funding_swing_private" and 0<=t-d["asof"]<=150
            and t<d["reset_at"] and isinstance(d["contracts"],dict)
            and all(math.isfinite(d[k]) for k in ("balance","equity","free_margin","used_margin"))):
            return d
    except (OSError,KeyError,TypeError,ValueError,AttributeError):
        pass
    return {}

def refresh():
    if os.getenv("FP_SWING_REFRESH")!="1":return snapshot()
    start=time.time()
    REQUEST.write_text(str(int(start)))
    try:
        for _ in range(46):
            d=snapshot()
            if d and d["asof"]>=start-2:return d
            if not REQUEST.exists():return {}
            time.sleep(2)
    finally:
        REQUEST.unlink(missing_ok=True)
    return {}

def prior_alerts(path):
    if not path.exists():return set()
    return set(json.loads(path.read_bytes()).get("hero_announced",[]))

def watch_levels(s):
    try:
        sign={"long":1,"short":-1}[s["direction"]]
        kind={"limit":1,"stop":-1}[s["order_type"]]
        e,sl,mark,tp=map(float,[s["entry_price"],s["stop_price"],s["current_price"],s["targets"][1]])
        return (all(math.isfinite(x) and x>0 for x in (e,sl,mark,tp)) and sign*(e-sl)>0
                and sign*(tp-e)>0 and kind*sign*(mark-e)>0)
    except (KeyError,IndexError,ValueError,TypeError):return False

def account_blocker(d):
    if not d:return "MT5 snapshot unavailable"
    if d["balance"]>=TARGET:return "Target balance reached. Check phase and trading days"
    if d.get("busy",True):return "MT5 position or pending order exists"
    if not d.get("daily_anchor"):return "Opening equity unverified"
    if min(d["balance"],d["equity"])<=max(TOTAL,daily_floor(d["daily_anchor"])):
        return "Loss threshold reached"
    return ""

def size(s,d,positions):
    s.update(hero=True,lot_size=None,risk_amount=0,position_size=0)
    reason=account_blocker(d)
    if reason:return reason
    if list(positions) or not watch_levels(s):return "Existing setup or invalid entry"
    name=s["display_name"].split()[0]
    ac=s["asset_class"]
    q=d["contracts"].get(name)
    if not q or ac not in LEVERAGE or not -3<=time.time()-q["timestamp"]<=150:return "Quote unavailable"
    if not all(math.isfinite(q[k]) and q[k]>0 for k in ("point_usd","margin","step","contract","min_lot","max_lot","bid","ask")) or q["ask"]<q["bid"]:
        return "Invalid instrument"
    e,stop,mark=[float(s[k]) for k in ("entry_price","stop_price","current_price")]
    mid=(q["bid"]+q["ask"])/2
    width=abs(e-stop)
    if abs(mid-mark)>min(width*.25,mid*.005):return "Reference and MT5 prices differ"
    sign=1 if s["direction"]=="long" else -1
    price=q["ask"] if sign>0 else q["bid"]
    order=1 if s["order_type"]=="limit" else -1
    if min((price-e)*sign*order,width,abs(s["targets"][1]-e))<=q["min_distance"]:
        return "Order not resting at MT5 quote"
    bal=min(SIZE,d["balance"],d["equity"])
    pct=RISK["reduced_risk_pct" if s.get("trade_context") in ("counter_trend","anticipatory") else "risk_per_trade_pct"]
    cal=s.get("calendar_blackout") or {}
    if cal.get("in_blackout"):pct*=max(0,min(1,float(cal.get("risk_multiplier",0))))
    buffer=SIZE*.0025
    room=min(d["balance"],d["equity"])-max(TOTAL,daily_floor(d["daily_anchor"]))-buffer
    budget=min(bal*pct/100,room)
    if budget<=0:return "No remaining risk budget"
    fee=10 if ac in ("forex","precious_metals") else (.0004*max(e,mid)*q["contract"] if ac=="crypto" else 0)
    loss=(width+q["ask"]-q["bid"])*q["point_usd"]+fee
    margin=max(q["margin"]*max(1,e/mid),max(e,mid)*q["point_usd"]/LEVERAGE[ac])
    available=min(.20*d["free_margin"],.20*bal-d["used_margin"])
    # Never scale up to consume the budget. Use the broker's instrument minimum.
    lots=q["min_lot"]
    if lots>q["max_lot"]:return "Invalid MT5 minimum"
    risk=math.ceil(lots*loss*100)/100
    if lots*margin>available or risk>budget:return "Minimum lot exceeds risk or margin"
    s.update(lot_size=lots,broker_symbol=name,units=lots*q["contract"],position_size=lots*q["point_usd"],
             risk_amount=risk,risk_usd_actual=risk,risk_usd_target=budget,hero_margin=lots*margin,
             hero_balance=d["balance"],mt5_min_lot=lots,sizing_tier="minimum_only",spec_verified=True,mt5_asof=d["asof"])
    return ""

def status(account):
    head="FundingPips | $5,000 Two Step | Phase 1 | Swing + Swap Free"
    text=[head,"Target $5,400 (8%) | Min 3 trading days | Overall floor $4,500",
          "Daily limit 5% of higher opening balance/equity | Platform midnight"]
    if account:
        when=datetime.fromtimestamp(account["asof"],timezone.utc).strftime("%d %b %H:%M UTC")
        text.append(f"MT5 {when} | Balance ${account['balance']:,.2f} | Equity ${account['equity']:,.2f}")
        if account.get("daily_anchor"):text.append(f"Est. daily floor ${daily_floor(account['daily_anchor']):,.2f} | To target ${max(0,TARGET-account['balance']):,.2f}")
    problem=account_blocker(account)
    if problem:text.append(problem+" | No lot size")
    text.append("MT5 minimum volume only | Skip if minimum exceeds risk or margin")
    text.append("Paper alerts only | Check FundingPips dashboard before acting.")
    return "\n".join(text)
