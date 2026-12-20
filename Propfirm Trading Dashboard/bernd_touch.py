"""First observed LIMIT touches. Paper-only, separate from order lifecycle."""
import argparse
import json
import math
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re
import time
from urllib.parse import quote
import requests
from campus_raw import details

ROOT=Path(__file__).resolve().parent
WATCH=ROOT/"swing_touches"
PAPER=ROOT/"paper_trader_state_funding_swing.json"
SCAN=ROOT/"scan_results_funding_swing.json"
CHANNEL=os.getenv("BERND_CHANNEL_ID","unset")
IST=timezone(timedelta(hours=5,minutes=30))
def read(path):
    return json.loads(path.read_bytes())

def save(path,v):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(v,allow_nan=False),encoding="utf8")
    os.replace(temp,path)

def epoch(s):
    d=datetime.fromisoformat(s)
    if d.tzinfo is None:
        raise ValueError("timezone required")
    return d.timestamp()

def stamp(t):
    return datetime.fromtimestamp(t,IST).strftime("%d %b %Y %H:%M IST")

def price(x):
    n=2 if x>=1000 else 3 if x>=10 else 5
    return f"{x:,.{n}f}"

def level_value(x):
    # Same precision as the published card. Filter Yahoo floating point noise.
    return float(price(x).replace(",",""))

def header(s):
    return "Bernd swing · FundingPips · "+" · ".join(str(s[k]) for k in ("income_strategy","htf","ltf") if s.get(k))

def arm(s, now, folder=WATCH):
    """Call only after Discord accepts the original signal. No account data stored."""
    if s.get("order_type")!="limit" or not s.get("hero") or not s.get("paper_trade_id"):
        return False
    ident=s["paper_trade_id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",ident):
        raise ValueError("invalid order")
    folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/(ident+".json")
    if path.exists():
        return False
    sign={"long":1,"short":-1}[s["direction"]]
    e,sl,tp=(float(v) for v in (s["entry_price"],s["stop_price"],s["targets"][1]))
    if not (all(math.isfinite(v) and v>0 for v in (e,sl,tp)) and sign*(e-sl)>0 and sign*(tp-e)>0):
        raise ValueError("bad levels")
    if not re.fullmatch(r"[A-Z0-9^=.-]{1,24}",s["symbol"]):
        raise ValueError("invalid ticker")
    row={k:s.get(k) for k in ("income_strategy","htf","ltf","symbol","direction","setup_key")}
    row.update(id=ident,entry=e,stop=sl,target=tp,sent=now,through=now,status="watching")
    save(path,row)
    return True

def state(w,paper,now,ages):
    saved=epoch(paper["saved_at"])
    stale=not 0<=now-saved<=6*3600
    if ages.get("_sessions"):
        from sessions import missed
        stale=missed(saved,now)
    if paper.get("account_blown",True) or stale:
        return "hold"
    # Retain pre-switch reference-only watches, never migrate a broker or paper order.
    if w.get("pre_switch"):
        if any(p.get("setup_key")==w["setup_key"] and
               (p.get("filled_at") or p.get("close_reason") not in (None,"","expired"))
               for p in paper["open_positions"]+paper["trade_history"]):
            return "retired"
        return "expired" if now>=w["expires"] else "pending"
    matches=[p for p in paper["open_positions"]+paper["trade_history"] if p["id"]==w["id"]]
    if len(matches)!=1:
        return "hold"
    p=matches[0]
    if (p.get("order_type")!="limit" or p.get("filled_at") or
        p.get("setup_key")!=w["setup_key"] or p.get("symbol")!=w["symbol"] or
        p.get("direction")!=w["direction"] or float(p["entry_price"])!=w["entry"] or
        float(p["stop_price"])!=w["stop"]):
        return "retired"
    if p["status"]=="cancelled" and p.get("close_reason")=="expired":
        return "expired"
    if p["status"]!="pending" or p.get("close_reason"):
        return "retired"
    age=ages[p["income_strategy"]]
    return "expired" if now>=epoch(p["placed_at"])+age*86400 else "pending"

def fetch(sym,through,now):
    # One minute candles catch a wick between polls. Individual Yahoo quotes
    # can arrive late. Never combine a futures entry with a spot trigger.
    r=requests.get("https://query1.finance.yahoo.com/v8/finance/chart/"+quote(sym,safe=""),
                   params={"period1":int(max(through-180,now-6*86400)),"period2":int(now)+1,"interval":"1m"},
                   headers={"User-Agent":"Mozilla/5.0"},timeout=8)
    r.raise_for_status()
    data=r.json()["chart"]["result"][0]
    meta=data["meta"]
    if meta["symbol"]!=sym or meta["dataGranularity"]!="1m":
        raise ValueError("different market")
    t=int(meta["regularMarketTime"])
    px=float(meta["regularMarketPrice"])
    if not (math.isfinite(px) and px>0 and 0<=time.time()-t<6*86400):
        raise ValueError("invalid quote")
    # A quote timestamp can advance while the minute series is empty.
    # Keep the checkpoint until we have candles to check for missed wicks.
    if not data.get("timestamp"):
        return None
    q=data["indicators"]["quote"][0]
    bars=[]
    for at,lo,hi in zip(data.get("timestamp") or [],q["low"],q["high"],strict=True):
        if lo is None or hi is None or at>t or at%60:
            continue
        if not (0<lo<=hi and math.isfinite(hi)):
            raise ValueError("bad candle")
        bars.append((at,lo,hi))
    return t,px,sorted(bars)

def evaluate(w,data,now):
    t,px,bars=data
    if t<=w["sent"] or t<w["through"] or t>now:
        return None
    if t-w["through"]>6*86400:
        return {"status":"history_gap"}
    # Discard the publication minute's OHLC. Its wick may predate Discord.
    # Revisit recent candles as the source can revise the last open minute.
    samples=[b for b in bars if b[0]>=max(w["sent"],w["through"]-180) and b[0]<=t]
    samples.append((t,px,px))
    buy=w["direction"]=="long"
    def meets(level,lo,hi):
        return level_value(lo)<=level_value(level) if buy else level_value(hi)>=level_value(level)
    if any(meets(w["stop"],l,h) for _,l,h in samples):
        return {"status":"stop_seen","through":t}
    hit=next((at for at,l,h in samples if meets(w["entry"],l,h)),None)
    if hit is None:
        return {"status":"watching","through":t}
    return dict(status="touch",touch=hit,through=t,mark=px)

def message(w,phase,scan,now):
    buy=w["direction"]=="long"
    at_level=(level_value(w["mark"])-level_value(w["entry"]))*(1 if buy else -1)<=0
    age=max(0,int((now-w["through"])/60))
    flags=[]
    if now-w["through"]>120 or now-w["touch"]>180:flags.append("DELAYED")
    if not at_level:flags.append("PRICE MOVED AWAY")
    if phase=="expired":flags.append("EXPIRED")
    if w.get("pre_switch"):flags.append("PRE-SWITCH LEVEL")
    flags.append("REVIEW ONLY")
    sym=w["symbol"]
    name={"GC=F":"Gold futures GC=F · not XAUUSD spot","SI=F":"Silver futures SI=F · not XAGUSD spot"}.get(sym,sym)
    title="BUY LIMIT" if buy else "SELL LIMIT"
    current=any(s.get("setup_key")==w["setup_key"] and s.get("order_type")=="limit"
                for s in scan.get("signals",[]))
    scan_time=epoch(scan["scan_time"])
    from sessions import missed
    listed=("listed" if current else "not listed") if not missed(scan_time,now) else "unknown · stale scan"
    return "\n".join([f"**{name} · {title} · FIRST OBSERVED TOUCH**",
        "**"+" · ".join(flags)+"**",header(w),
        f"Original alert {stamp(w['sent'])} · {int((now-w['sent'])/86400)} days ago",
        f"Entry {price(w['entry'])} · Original SL {price(w['stop'])} · TP {price(w['target'])}",
        f"Touch minute {stamp(w['touch'])}",
        f"Yahoo reference {price(w['mark'])} at {stamp(w['through'])} · {age} min feed lag",
        f"Bernd scan {stamp(scan_time)} · {listed}",
        details(scan,sym),
        "Historical level only. Order expired. No re-entry." if phase=="expired"
        else "Price observation only. Check broker quote and swing setup. No broker fill confirmed."])

def deliver(path,w,body,url,user):
    # Reserve before sending. An ambiguous timeout must never duplicate the ping.
    w.update(status="delivery_uncertain")
    save(path,w)
    payload={"content":f"<@{user}>\n"+body,"allowed_mentions":{"parse":[],"users":[user]},
             "username":"Azalyst · Bernd swing"}
    r=requests.post(url,params={"wait":"true"},json=payload,timeout=12,allow_redirects=False)
    if r.status_code==429:
        w.update(status="watching",through=w["touch"]-1)
    elif r.status_code==200 and r.json().get("channel_id")==CHANNEL:
        w.update(status="sent",message_id=r.json()["id"])
    else:
        print("Delivery needs review",w["id"],r.status_code)
    save(path,w)

def settings():
    import yaml
    from BP_paper_trader import PaperTrader
    config=yaml.safe_load((ROOT/"BP_config.yaml").read_bytes())
    override=yaml.safe_load((ROOT/"BP_config_funding_swing.yaml").read_bytes())
    config["risk"].update(override.get("risk",{}))
    trader=PaperTrader(config)
    return {k:trader._pending_expiry_days_for(k) for k in ("weekly","monthly","daily","intraday")}

def destination():
    if "DISCORD_USER_ID" not in os.environ:
        for line in (ROOT/".secrets.bat").read_text().splitlines():
            m=re.fullmatch(r"set DISCORD_USER_ID=(\d+)",line.strip(),re.I)
            if m:os.environ["DISCORD_USER_ID"]=m[1]
    url=os.environ["DISCORD_WEBHOOK_URL"]
    user=os.environ["DISCORD_USER_ID"]
    if not re.fullmatch(r"https://discord(?:app)?\.com/api/webhooks/\d+/[\w.-]+",url) or not user.isdigit():
        raise ValueError("check webhook settings")
    check=requests.get(url,timeout=8,allow_redirects=False)
    if check.status_code!=200 or check.json()["channel_id"]!=CHANNEL:
        raise ValueError("wrong Discord destination")
    return url,user

def tick(live):
    paths=sorted(WATCH.glob("*.json"))
    todo=[]
    for path in paths:
        w=read(path)
        if w["status"]=="watching":todo.append((path,w))
    print(datetime.now(timezone.utc).isoformat(),"watching",len(todo),"recorded",len(paths),flush=True)
    if not todo:return
    ages=settings()
    ages["_sessions"]=True
    for path,w in todo:
        try:
            now=time.time()
            phase=state(w,read(PAPER),now,ages)
            if phase=="hold":continue
            if phase=="retired":result={"status":"retired"}
            else:
                # Quotes can update in flight. Reject timestamps after receipt.
                quote_data=fetch(w["symbol"],w["through"],now)
                if quote_data is None:
                    print("No minute bars",w["symbol"],"retrying from same checkpoint")
                    continue
                result=evaluate(w,quote_data,time.time())
            if not result:continue
            w.update(result)
            if w["status"]!="touch":
                if live:save(path,w)
                continue
            scan=read(ROOT/"previous_reference.json" if w.get("pre_switch") and not SCAN.exists() else SCAN)
            if scan["account"]["prop_firm"]["breached"]:continue
            dest=destination() if live else ()
            now=time.time()
            phase=state(w,read(PAPER),now,ages)
            if phase not in ("pending","expired"):continue
            body=message(w,phase,scan,now)
            if live:deliver(path,w,body,*dest)
            else:print(body)
        except Exception as exc:
            print("Check failed",w["id"],type(exc).__name__)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    tick(args.live)


