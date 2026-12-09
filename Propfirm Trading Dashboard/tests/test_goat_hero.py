from types import SimpleNamespace
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import goat_hero as g


def data():
    return dict(balance=4995.42,equity=4995.42,unprotected=False,daily_anchor=4715.06/.97,
                total_floor=4767.61,free_margin=4995.42,used_margin=0,reserved=0,floating=0,
                busy_symbols=[], contracts={"EURUSD.x":dict(tick_age=2,bid=1.09998,ask=1.1,
                min_lot=.01,max_lot=100,step=.01,point_usd=100000,margin=2200,contract=100000)})


def signal():
    return dict(symbol="EURUSD=X",display_name="EURUSD",asset_class="forex",direction="long",
                current_price=1.1,entry_price=1.099,stop_price=1.098,targets=[1.1,1.101])


def test_size_floors_lots_and_includes_costs():
    s=signal()
    assert not g.size(s,data(),[])
    assert s["lot_size"]==.11 and 12<s["risk_amount"]<=12.49


def test_caps_portfolio_and_margin():
    d=data()
    p=SimpleNamespace(symbol="other",risk_amount=35,hero_margin=480)
    s=signal()
    assert not g.size(s,d,[p])
    assert s["risk_amount"]+35<=d["balance"]*.0075
    d["used_margin"]=990
    assert g.size(signal(),d,[])
    d=data();d["total_floor"]=4990
    assert g.size(signal(),d,[])


def test_missing_snapshot_stale_quote_unprotected_and_wide_stop():
    assert g.size(signal(),{},[])
    d=data();d["unprotected"]=True
    assert g.size(signal(),d,[])
    d=data();d["contracts"]["EURUSD.x"]["tick_age"]=300
    assert g.size(signal(),d,[])
    s=signal();s["stop_price"]=1.06
    assert g.size(s,data(),[]) and s["lot_size"] is None

