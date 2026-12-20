from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

import bernd_touch as touch
import send_discord as sender
from sessions import missed, next_start


@pytest.mark.parametrize("day", ["2026-12-18", "2026-12-19", "2026-12-20", "2027-03-14", "2027-11-07"])
def test_six_utc_starts_every_day(day):
    start = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    at = start - timedelta(seconds=1)
    for h in range(0, 25, 4):
        slot = start + timedelta(hours=h)
        assert next_start(at) == slot
        assert next_start(slot - timedelta(seconds=1)) == slot
        at = slot


def test_hold_after_missed_run():
    t = datetime(2026, 12, 20, 20, tzinfo=timezone.utc).timestamp()
    assert not missed(t - 4*3600, t + 7199)
    assert missed(t - 4*3600, t + 7200)
    assert not missed(t + 1800, t + 7200)
    assert missed(t + 1, t)


def test_empty_series_keeps_checkpoint(monkeypatch, tmp_path):
    q = Mock()
    q.json.return_value = {"chart":{"result":[{"meta":dict(symbol="AUDJPY=X",dataGranularity="1m",
        regularMarketTime=102,regularMarketPrice=101.5),"indicators":{"quote":[{}]}}]}}
    monkeypatch.setattr(touch.requests, "get", lambda *a, **k:q)
    monkeypatch.setattr(touch.time, "time", lambda:103)
    monkeypatch.setattr(touch, "WATCH", tmp_path)
    monkeypatch.setattr(touch, "settings", lambda:{})
    monkeypatch.setattr(touch, "PAPER", tmp_path/"paper")
    touch.save(touch.PAPER, dict(saved_at="1970-01-01T00:00:00+00:00", account_blown=False,
                                 open_positions=[], trade_history=[]))
    path = tmp_path/"watch.json"
    watch = dict(id="test",symbol="AUDJPY=X",status="watching",through=60,pre_switch=True,expires=150)
    touch.save(path, watch)
    touch.tick(True)
    assert touch.read(path) == watch


def test_one_result_per_scan_and_retry(tmp_path, monkeypatch):
    post = Mock(side_effect=[False, True, True])
    monkeypatch.setattr(sender, "post_to_discord", post)
    monkeypatch.setattr(sender.time, "sleep", lambda _:None)
    path, state = tmp_path/"scan", tmp_path/"state"
    now = "2026-12-20T20:30:00+00:00"
    args = ["--input", str(path), "--state", str(state), "--webhook-url", "mock", "--now", now]
    data = dict(scan_time="2026-12-20T20:00:02+00:00", account={"funding_swing":{}},
                watchlist_scanned=41, signals=[], errors=[], positions=[], pending_orders=[])
    touch.save(path, data)
    assert sender.main(args) == 1
    assert not state.exists()
    assert sender.main(args) == 0
    assert sender.main(args) == 0
    assert post.call_count == 2
    msg = post.call_args.args[1]
    for phrase in ["41 symbols", "0 errors", "0 setups for review", "0 new alerts", "MT5 snapshot unavailable",
                   "No lot size", "21 Dec 05:30 IST", "Paper only"]:
        assert phrase in msg
    assert post.call_args.kwargs["user_id"] is None
    data.update(scan_time="2026-12-21T00:00:00+00:00", errors=["feed"])
    touch.save(path, data)
    args[-1] = "2026-12-21T00:26:00+00:00"
    assert sender.main(args) == 0
    assert post.call_count == 3
    assert "DAILY STATUS" not in post.call_args.args[1]
    assert "1 error" in post.call_args.args[1]
    assert touch.read(state)["swing_result_sent"] == data["scan_time"]


def test_weekend_candidate_no_order_preserves_existing_setups(tmp_path, monkeypatch):
    from weekend_review import review
    from copy import deepcopy
    from datetime import date
    def bank(stamp):
        return dict(cot_report=[dict(date=stamp,comm_net=10,lspec_net=-1,sspec_net=-9)])
    base = dict(symbol='EURUSD=X',display_name='EURUSD',direction='long',entry_price=1.05,
                stop_price=1.04,current_price=1.06,targets=[1.06,1.07],order_type='limit',
                qualifier_scores={'composite':9},setup_key='eur',hero=True,paper_trade_id=None)
    scan = dict(scan_time='2026-12-19T04:00:00+00:00', account={'funding_swing':{}},
                pending_orders=[dict(id='existing',symbol='EURUSD=X',setup_key='earlier')],
                positions=[], signals=[base,dict(base,setup_key='below',composite=1,qualifier_scores={})],
                indicators={'EURUSD=X':bank('2026-12-15')}, watchlist_scanned=41)
    previous = dict(latest={'EURUSD=X':'2026-12-08'})
    original = deepcopy(scan)
    lines, memory = review(scan,date(2026,12,19),previous,[base])
    assert 'Newer COT 2026-12-15' in lines[1]
    assert scan == original
    for day in [date(2026,12,20), date(2026,12,21)]:
        repeat, _ = review(scan,day,memory,[base,base])
        assert len(repeat) == 2 and "Newer COT" not in repeat[1]
        assert "Entry 1.05000 | SL 1.04000 | TP 1.07000" in repeat[1]
    assert not review(scan,date(2026,12,21),memory,[])[0]
    assert 'Newer' not in review(scan,date(2026,12,19),{},[base])[0][1]
    monkeypatch.setattr(sender, '_load_alert_composite', lambda:5.5)
    post = Mock(return_value=True)
    monkeypatch.setattr(sender, 'post_to_discord', post)
    monkeypatch.setattr(sender.time, 'sleep', lambda _:None)
    path, state = tmp_path/'scan', tmp_path/'state'
    touch.save(path, scan)
    touch.save(state, dict(weekend_review=previous,hero_announced=['earlier'],hero_announced_orders=['existing'],
                           pending_orders_seen={'existing':dict(symbol='EURUSD=X')}))
    args = ['--input',str(path),'--state',str(state),'--webhook-url','mock','--now',scan['scan_time']]
    assert sender.main(args) == 0
    msg = post.call_args.args[1]
    assert 'WEEKEND REVIEW ONLY' in msg and msg.count('EURUSD LONG') == 1
    assert '1 pending' in msg and '1 setup for review' in msg and '0 new alerts' in msg
    assert touch.read(state)['hero_announced'] == ['earlier']
    assert list(touch.read(state)['pending_orders_seen']) == ['existing']
    assert touch.read(path) == original
    assert post.call_count == 1


def test_newer_cot_first_only_on_valid_inputs():
    from weekend_review import review
    from datetime import date
    def bank(stamp):
        return dict(cot_report=[dict(date=stamp,comm_net=10,lspec_net=-1,sspec_net=-9)])
    c = dict(symbol='EURJPY=X',direction='long',entry_price=100,stop_price=99,
             current_price=101,targets=[101,102],order_type='limit',setup_key='cross')
    scan = dict(indicators={'EURUSD=X':bank('2026-12-15'),'USDJPY=X':bank('2026-12-15')})
    previous = dict(latest={'EURUSD=X':'2026-12-08','USDJPY=X':'2026-12-08'})
    lines, memory = review(scan,date(2026,12,18),previous,[c])
    assert "Newer COT" in lines[1] and "WEEKEND" not in lines[0]
    rows = [dict(c,symbol='GC=F',setup_key='gold'), c, dict(c,stop_price=105,setup_key='invalid')]
    lines, _ = review(scan,date(2026,12,19),memory,rows)
    assert len(lines)==3 and 'EURJPY=X LONG | COT (FX legs)' in lines[1]
    assert 'COT unavailable' in lines[2]
    scan['indicators']['USDJPY=X'] = bank('2026-12-22')
    assert 'unavailable' in review(scan,date(2026,12,20),memory,[c])[0][1]


def test_old_alert_reappears_only_if_current_scan_still_qualifies(tmp_path, monkeypatch):
    post = Mock(return_value=True)
    monkeypatch.setattr(sender, 'post_to_discord', post)
    monkeypatch.setattr(sender.time, 'sleep', lambda _:None)
    path, state = tmp_path/'scan', tmp_path/'state'
    s = dict(symbol='CHFJPY=X',display_name='CHFJPY',direction='long',entry_price=184.594559,
             stop_price=184.149994,current_price=185.615005,targets=[185.039124,185.483688],
             order_type='limit',qualifier_scores={'composite':7.55},setup_key='old',
             hero=True,paper_trade_id=None,calendar_blackout={'cot_suppressed':True},
             speed_bump_warning=True)
    bank = dict(cot_report=[dict(date='2026-12-16',comm_net=10,lspec_net=-1,sspec_net=-9)])
    data = dict(account={'funding_swing':{}},signals=[s],watchlist_scanned=41,
                indicators={'USDCHF=X':bank,'USDJPY=X':bank})
    touch.save(state,dict(hero_announced=['old'],weekend_review=dict(
        latest={'USDCHF=X':'2026-12-14','USDJPY=X':'2026-12-14'})))
    for i,hh in enumerate(['16','20']):
        data['scan_time']=f'2026-12-20T{hh}:00:00+00:00'
        touch.save(path,data)
        args=['--input',str(path),'--state',str(state),'--webhook-url','mock','--now',data['scan_time']]
        assert sender.main(args) == sender.main(args) == 0
        assert post.call_count == i+1
        msg=post.call_args.args[1]
        assert 'CHFJPY LONG' in msg and '1 setup for review' in msg and '0 new alerts' in msg
        assert 'Entry 184.595 | SL 184.150 | TP 185.484 | 7.55/10' in msg
        assert 'COT filter active' in msg and 'Opposing zone' in msg
        assert ('Newer COT' in msg) == (i==0)
        assert touch.read(state)['hero_announced']==['old']
    data.update(signals=[],scan_time='2026-12-21T00:00:00+00:00')
    touch.save(path,data)
    args[-1]=data['scan_time']
    assert sender.main(args)==0 and 'CHFJPY' not in post.call_args.args[1]
