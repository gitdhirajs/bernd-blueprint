"""Publish a read-only GOAT MT5 risk snapshot to the Bernd scanner."""
import argparse
import collections
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import psutil
import win32api
import win32job
import tempfile
import time

import MetaTrader5 as mt5

TERMINAL = r"C:\Program Files\Goat Funded MT5 Terminal\terminal64.exe"
REMOTE = "ubuntu@80.225.240.120"
SNAPSHOT = "goat-hero-mt5.json"
LOCAL = Path(os.environ["LOCALAPPDATA"]) / "Azalyst" / SNAPSHOT


def fingerprint(login):
    return hashlib.sha256(f"GoatFunded-Server:{login}".encode()).hexdigest()


def collect(account_key, previous, floor):
    info = mt5.account_info()
    if (not info or not mt5.terminal_info().connected or info.server != "GoatFunded-Server"
            or info.currency != "USD" or fingerprint(info.login) != account_key):
        raise RuntimeError("Expected connected GOAT USD account")
    now = datetime.now(timezone.utc)
    deals = mt5.history_deals_get(datetime(2020, 1, 1, tzinfo=timezone.utc), now + timedelta(days=1))
    positions, orders = mt5.positions_get(), mt5.orders_get()
    if not deals or positions is None or orders is None:
        raise RuntimeError("Incomplete MT5 history or exposure")
    trades = sorted(deals, key=lambda d: (d.time_msc, d.ticket))
    if trades[0].type != 2 or trades[0].profit != 5000:
        raise RuntimeError("Initial deposit differs from HERO configuration")
    balance = peak = best = worst = 0.0
    daily = collections.defaultdict(float)
    entry_cost = collections.defaultdict(float)
    remaining = collections.defaultdict(float)
    changes = collections.defaultdict(float)
    extra_cash = False
    for d in trades:
        net = d.profit + d.swap + d.commission + d.fee
        balance += net
        peak = max(peak, balance)
        if d.type not in (0, 1):
            extra_cash |= d.ticket != trades[0].ticket
            continue
        # GOAT MT5 stamps deals in broker wall time. Midnight is FX rollover.
        day = datetime.fromtimestamp(d.time, timezone.utc).date().isoformat()
        daily[day] += net
        changes[(day, d.position_id)] += d.volume if d.entry == 0 else -d.volume
        if d.entry == 0:
            entry_cost[d.position_id] += net
            remaining[d.position_id] += d.volume
        elif d.entry in (1, 3):
            available = remaining[d.position_id]
            cost = entry_cost[d.position_id] * min(1, d.volume / available) if available > 0 else 0
            entry_cost[d.position_id] -= cost
            remaining[d.position_id] -= d.volume
            best, worst = max(best, net + cost), min(worst, net + cost)
        else:
            extra_cash = True
    if abs(balance - info.balance) > 0.05:
        raise RuntimeError("MT5 deal history does not reconcile to account balance")
    # Fail closed on a payout/account adjustment pending a fresh baseline.
    if extra_cash:
        raise RuntimeError("Account cash adjustment requires a new reward-cycle baseline")
    clock = mt5.symbol_info_tick("BTCUSD.x")
    if not clock or abs(clock.time - now.timestamp()) > 4 * 3600:
        raise RuntimeError("Missing broker clock")
    offset = round((clock.time - now.timestamp()) / 3600)
    if abs(clock.time - now.timestamp() - 3600 * offset) > 120:
        raise RuntimeError("MT5 clock tick is stale")
    day = datetime.fromtimestamp(clock.time, timezone.utc).date().isoformat()
    carried = collections.defaultdict(float)
    for (event_day, pos), vol in changes.items():
        if event_day < day:
            carried[pos] += vol
    rollover_flat = all(abs(v) < 1e-7 for v in carried.values())
    if previous.get("account_key") != account_key:
        previous = {}
    starting = info.balance - daily[day]
    if previous.get("day") == day and previous.get("daily_anchor") is not None:
        anchor = previous["daily_anchor"]
    elif rollover_flat:
        anchor = starting
    else:
        anchor = None

    if day == "2026-11-13":
        anchor = 4715.06 / .97  # Confirmed on this account's trading objectives page.
    pending_margin = 0.0
    busy_symbols = set()
    contracts = {}
    exposure = sum(max(0, -p.profit - p.swap) for p in positions)
    risk = 0.0
    unprotected = False
    for item in (*positions, *orders):
        pending = hasattr(item, "volume_current")
        long = item.type in (0, 2, 4, 6)
        volume = item.volume_current if pending else item.volume
        busy_symbols.add(item.symbol)
        entry = item.price_open
        if pending:
            margin = mt5.order_calc_margin(0 if long else 1,item.symbol,volume,entry)
            if margin is None or not math.isfinite(margin):
                unprotected = True
            else:
                pending_margin += margin
        if not item.sl or (pending and item.type in (6, 7)):
            unprotected = True
            continue
        loss = mt5.order_calc_profit(0 if long else 1, item.symbol, volume, entry, item.sl)
        if loss is None or not math.isfinite(loss):
            unprotected = True
            continue
        risk += max(0, -loss, 0 if pending else -item.profit-item.swap) + 10 * volume
    if previous.get("breach_seen"):
        breach_seen = True
    else:
        breach_seen = False
    for s in mt5.symbols_get() or ():
        if not s.name.endswith(".x") or s.trade_mode != mt5.SYMBOL_TRADE_MODE_FULL:
            continue
        # Metadata/quotes only; Market Watch subscription cannot place a trade.
        if not s.visible and not mt5.symbol_select(s.name, True):
            continue
        s = mt5.symbol_info(s.name)
        tick = mt5.symbol_info_tick(s.name)
        if not tick or not (tick.ask >= tick.bid > 0) or s.trade_tick_size <= 0:
            continue
        step = s.trade_tick_size
        unit_loss = mt5.order_calc_profit(0, s.name, 1.0, tick.ask, tick.ask-step)
        sell_loss = mt5.order_calc_profit(1, s.name, 1.0, tick.bid, tick.bid+step)
        margins = [mt5.order_calc_margin(side,s.name,1.0,price) for side,price in ((0,tick.ask),(1,tick.bid))]
        if None in (unit_loss, sell_loss, *margins) or min(margins)<=0:
            continue
        # Broker ticks carry server wall time; compare with the liquid BTC clock.
        contracts[s.name] = dict(point_usd=max(abs(unit_loss),abs(sell_loss))/step,
            min_lot=s.volume_min, step=s.volume_step, max_lot=s.volume_max,
            contract=s.trade_contract_size, bid=tick.bid, ask=tick.ask, margin=max(margins),
            tick_age=max(0, clock.time-tick.time))
    hwm = max(peak, info.balance, info.equity, previous.get("high",0))
    observed = min(5000, hwm-250)
    # Until a dashboard floor is supplied, reserve against the strictest possible
    # trailing floor. Historical closed balances alone cannot prove an equity peak.
    bound = 5000 if floor is None else max(floor, observed)
    breach_seen |= (exposure >= info.balance*.01 or min(info.balance, info.equity) <= bound
                    or (anchor is not None and min(info.balance,info.equity) <= anchor*.97))
    completed = {k:round(v,2) for k,v in daily.items() if k < day}
    return dict(breach_seen=breach_seen, asof=time.time(), account_key=account_key, balance=info.balance, equity=info.equity,
        high=hwm, observed_floor=observed, total_floor=bound, dashboard_floor=floor,
        daily_anchor=anchor, day=day, floating=round(exposure,2),
        reserved=round(risk,2), unprotected=unprotected, free_margin=info.margin_free,
        contracts=contracts, used_margin=info.margin+pending_margin, busy_symbols=sorted(busy_symbols), good_days=sum(v>=25 for v in completed.values()), today_net=round(daily[day],2),
        best_day=round(max(daily.values(),default=0),2), cycle_net=round(info.balance-5000,2),
        best_trade=round(best,2), worst_trade=round(worst,2), positions=len(positions), orders=len(orders))


def read_open_terminal(account_key, floor):
    # Confine this worker to one process, including during an MT5 shutdown race.
    job = win32job.CreateJobObject(None, "")
    limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
    limits["BasicLimitInformation"]["ActiveProcessLimit"] = 1
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
    if not any(os.path.normcase(p.info["exe"] or "") == os.path.normcase(TERMINAL)
               for p in psutil.process_iter(["exe"])):
        return None
    if not mt5.initialize(path=TERMINAL, timeout=6000):
        return None
    try:
        previous = json.loads(LOCAL.read_text()) if LOCAL.exists() else {}
        return collect(account_key, previous, floor)
    finally:
        mt5.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account-key", required=True)
    ap.add_argument("--floor", type=float)
    ap.add_argument("--read-open-terminal", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.floor is not None and not 4750 <= args.floor <= 5000:
        raise ValueError("Dashboard trailing floor must be between 4750 and 5000")
    if args.read_open_terminal:
        value = read_open_terminal(args.account_key, args.floor)
        if value is not None:
            sys.stdout.buffer.write(json.dumps(value, allow_nan=False).encode())
        return
    # SSH upload runs outside the restricted MT5 reader.
    run = subprocess.run([sys.executable, __file__, *sys.argv[1:], "--read-open-terminal"],
                         capture_output=True, check=True, timeout=30)
    if not run.stdout.strip():
        return
    snapshot = json.loads(run.stdout)
    data = json.dumps(snapshot,allow_nan=False).encode()
    LOCAL.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=LOCAL.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,LOCAL)
    remote_cmd = ("umask 077; cd /home/ubuntu/.config && tmp=$(mktemp .goat-hero.XXXXXX) "
                  "&& cat > \"$tmp\" && mv -f \"$tmp\" " + SNAPSHOT)
    subprocess.run(["ssh","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=8",
                    "-i",str(Path.home()/".ssh"/"azalyst_oracle"),REMOTE,remote_cmd],
                   input=data,check=True,timeout=25)


if __name__ == "__main__":
    main()

