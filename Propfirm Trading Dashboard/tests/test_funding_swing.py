from datetime import datetime, timezone
import time
import json
from pathlib import Path
import yaml
import pytest
import funding_swing as f
from BP_paper_trader import PaperTrader
import run_scanner as scan
import send_discord as sender
import bernd_touch as touch

def example():
    q=dict(point_usd=100,contract=100,margin=36000,bid=3600,ask=3600.20,timestamp=time.time(),
           step=.01,min_lot=.01,max_lot=5,min_distance=0)
    d=dict(profile='funding_swing_private',asof=time.time(),busy=False,daily_anchor=5000,
           reset_at=time.time()+5000,balance=4998.98,equity=4998.98,contracts={'XAUUSD':q},
           free_margin=4998.98,used_margin=0)
    s=dict(symbol='GC=F',display_name='XAUUSD (Gold)',direction='long',entry_price=3595,
           stop_price=3585,current_price=3600,targets=[3605,3615],order_type='limit',
           asset_class='precious_metals',income_strategy='weekly',htf='1wk',ltf='1d')
    return s,d

def test_limits_and_display():
    s,d=example()
    assert f.size(s,d,[])==""
    assert s['lot_size']==.01 and 10.29<s['risk_amount']<10.32 and s['hero_margin']>=720
    a=sender._format_signal_block(s,0)
    assert "FundingPips Swing MT5" in a and "PAPER REVIEW" in a and "GOAT" not in a and "[TAKE]" not in a
    text=f.status(d)
    for word in ('$4,750.00','$4,500','$401.02','3 trading days','$5,400','5%'):assert word in text
    assert 'No lot size' in f.status({})

@pytest.mark.parametrize('change',[dict(balance=5400),dict(busy=True),dict(daily_anchor=None),
    dict(equity=4750),dict(free_margin=20),dict(daily_anchor=5200,equity=4940),dict(equity=4499)])
def test_no_size(change):
    s,d=example()
    assert f.size(s,{**d,**change},[]) and not s['lot_size']

def test_withhold():
    for field,val in [('stop_price',3550),('trade_context','counter_trend'),('current_price',3630),
                     ('entry_price',3601),('calendar_blackout',dict(in_blackout=True,risk_multiplier=0))]:
        s,d=example()
        s[field]=val
        assert f.size(s,d,[]) and not s["lot_size"]
    s,d=example()
    d["contracts"]["XAUUSD"]["timestamp"]-=180
    assert f.size(s,d,[]) and not s["lot_size"]

def test_live_profile(monkeypatch):
    monkeypatch.setattr("sys.argv",["run_scanner.py","--profile","funding_swing"])
    scan._apply_profile()
    c=scan._load_profile_config()
    t=PaperTrader(c)
    assert t.max_daily_loss==250 and t.max_total_loss==500 and t.profit_target_pct==8 and t.balance==5000
    assert t.max_positions==1 and t._pending_expiry_days_for("weekly")==14
    assert scan.PAPER_STATE_FILE.name=="paper_trader_state_funding_swing.json"
    assert c["active_strategy"]=="weekly" and scan.STRATEGY_TIMEFRAMES["weekly"]["ltf"]=="1d"
    assert c['risk']['correlation_check_enabled'] and len(c["watchlist"])==41
    t.today_starting_equity=5200
    assert t.max_daily_loss==260
    t.balance=4940
    assert t.is_breached()[0]

@pytest.mark.parametrize('month,hour',[(1,22),(7,21)])
def test_reset(month,hour):
    assert f.platform_day(datetime(2026,month,12,hour-1,59,tzinfo=timezone.utc)).endswith("-12")
    assert f.platform_day(datetime(2026,month,12,hour,tzinfo=timezone.utc)).endswith("-13")

def test_read_only_snapshot(monkeypatch,tmp_path):
    s,d=example()
    path=tmp_path/"input"
    monkeypatch.setattr(f,"SNAPSHOT",path)
    path.write_text(json.dumps(d))
    assert f.snapshot()
    for change in [dict(profile='other'),dict(asof=time.time()-200),dict(reset_at=time.time()-1)]:
        path.write_text(json.dumps({**d,**change}))
        assert not f.snapshot()

def test_old_level():
    w=dict(pre_switch=True,setup_key='a',expires=20000)
    p=dict(saved_at=datetime.fromtimestamp(0,timezone.utc).isoformat(),open_positions=[],trade_history=[],account_blown=False)
    assert touch.state(w,p,4*3600,{})=="pending"
    assert touch.state(w,p,20001,{})=="expired"
    p["trade_history"].append(dict(setup_key='a',close_reason='drifted'))
    assert touch.state(w,p,4*3600,{})=="retired"
    assert touch.state(w,p,7*3600,{})=="hold"

@pytest.mark.parametrize("online", [True,False])
def test_paper_route(tmp_path,monkeypatch,online):
    """Exercise actual scan loop, paper ledger, diff, formatting and dedup offline."""
    import pandas as pd
    from unittest.mock import Mock
    monkeypatch.setattr(scan,'STATE_DIR',tmp_path)
    monkeypatch.setattr(scan,'PAPER_STATE_FILE',tmp_path/'paper_trader_state_funding_swing.json')
    monkeypatch.setattr(scan,'PROFILE_SUFFIX','_funding_swing')
    monkeypatch.setattr(scan,'PROFILE_CONFIG','BP_config_funding_swing.yaml')
    monkeypatch.setattr(sender,"draw_chart",None)
    c=scan._load_profile_config()
    row=next(row for row in c["watchlist"] if row["symbol"]=="EURUSD=X")
    s,d=example()
    s.update(symbol=row['symbol'],display_name=row['name'],asset_class='forex',
        entry_price=1.065,stop_price=1.062,current_price=1.066,targets=[1.068,1.071,1.074],
        qualifier_scores={'composite':8.3},zone_id='demo',setup_key='EURUSD-demo',
        signal_time=datetime.now(timezone.utc).isoformat(),fx_seasonality_context='bearish')
    d["contracts"]["EURUSD"]=dict(point_usd=100000,contract=100000,margin=3553,bid=1.06598,
        ask=1.06602,timestamp=time.time(),step=.01,min_lot=.01,max_lot=20,min_distance=0)
    monkeypatch.setattr(f,'refresh',lambda:d if online else {})
    fetch=Mock()
    fetch.fetch_ohlcv.return_value=pd.DataFrame()
    monkeypatch.setattr(scan,"DataFetcher",lambda **kw:fetch)
    monkeypatch.setattr(scan,"scan_symbol",lambda *args:dict(signal=s,indicators={}))
    result=scan.scan_all_markets(c,[row])
    assert not result["errors"] and len(result["pending_orders"])==1 and not result["positions"]
    assert "funding_swing" in result["account"] and "goat_hero" not in result["account"]
    new=sender.compute_events(result,{})["new_signals"]
    assert len(new)==1
    msg=sender.build_signals_messages(result,new)[0]['content']
    assert "FundingPips" in msg and 'CONFLICT - review' in msg and 'GOAT' not in msg
    if online:
        assert "MIN 0.01 lots" in msg and 'PAPER REVIEW' in msg
    else:
        assert "WATCH ONLY" in msg and " lots" not in msg
    assert not sender.compute_events(result,dict(hero_announced=["EURUSD-demo"]))["new_signals"]

@pytest.mark.parametrize("minimum",[.001,.01,.05,.10])
def test_no_scaling(minimum):
    s,d=example()
    s.update(stop_price=3590)
    d["contracts"]["XAUUSD"].update(min_lot=minimum,step=minimum,point_usd=1,margin=50)
    assert f.size(s,d,[])==""
    assert s['lot_size']==minimum==s['mt5_min_lot']
    assert s["risk_amount"]<12.5

def test_watch_minimum_over_budget():
    s,d=example()
    s.update(stop_price=3550)
    s['sizing_note']=f.size(s,d,[])
    assert s["sizing_note"]=="Minimum lot exceeds risk or margin" and not s["lot_size"]
    msg=sender._format_signal_block(dict(s,hero_watch=True),0)
    assert "WATCH ONLY" in msg and "SKIP" in msg and "PAPER REVIEW" not in msg


def test_inflight_quote(monkeypatch):
    from unittest.mock import Mock
    q=Mock()
    q.json.return_value={"chart":{"result":[{"meta":dict(symbol="AUDJPY=X",dataGranularity="1m",
        regularMarketTime=102,regularMarketPrice=101.5),"timestamp":[60],
        "indicators":{"quote":[{"low":[101],"high":[102]}]}}]}}
    monkeypatch.setattr(touch.requests,'get',lambda *a,**k:q)
    monkeypatch.setattr(touch.time,"time",lambda:103)
    assert touch.fetch("AUDJPY=X",60,100)[0]==102
    monkeypatch.setattr(touch.time,"time",lambda:101)
    with pytest.raises(ValueError,match="invalid quote"):touch.fetch("AUDJPY=X",60,100)
