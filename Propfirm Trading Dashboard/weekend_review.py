"""Display the current Bernd scan's valid levels independently of alert history."""
from datetime import timedelta
from math import isfinite

from campus_raw import LEGS, raw
from funding_swing import watch_levels


def report_dates(scan, day):
    dates = {}
    for symbol, bank in (scan.get("indicators") or {}).items():
        try:
            stamp, _ = raw((bank or {}).get("cot_report") or [], day)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
        dates[symbol] = stamp.isoformat()
    return dates


def sources(symbol):
    if symbol.endswith("=X") and len(symbol) == 8:
        return [LEGS[c] for c in (symbol[:3], symbol[3:6]) if c in LEGS]
    return [symbol]


def level_text(s):
    def price(value):
        value = float(value)
        places = 2 if value >= 1000 else 3 if value >= 10 else 5
        return f"{value:.{places}f}"
    row = (f"{s['order_type'].upper()} | Entry {price(s['entry_price'])} | "
           f"SL {price(s['stop_price'])} | TP {price(s['targets'][1])}")
    score = (s.get("qualifier_scores") or {}).get("composite", s.get("composite"))
    if isinstance(score, (int, float)) and isfinite(score):
        row += f" | {score:.2f}/10"
    if s.get("speed_bump_warning"):
        row += " | Opposing zone"
    return row


def review(scan, day, previous, candidates):
    """Compare valid dates only. A first observation never proves a new release."""
    current = report_dates(scan, day)
    latest = dict(previous.get("latest") or {})
    # Keep this week's comparison even if the setup arrives after the report.
    week = (day - timedelta(days=day.weekday())).isoformat()
    same_week = previous.get("week") == week
    changed = dict(previous.get("changed", {})) if same_week else {}
    seen = set(previous.get("seen", [])) if same_week else set()
    for sym, stamp in current.items():
        old = latest.get(sym)
        if old and stamp > old and stamp >= week:
            changed[sym] = stamp
        latest[sym] = max(old or "", stamp)
    flagged = []
    included = set()
    for s in candidates:
        symbol = s.get("symbol")
        key = s.get("setup_key")
        if not symbol or not key or key in included or not watch_levels(s):
            continue
        included.add(key)
        keys = sources(symbol)
        stamps = [current.get(k, "") for k in keys]
        signature = "|".join([key, *stamps])
        complete = bool(stamps) and all(stamps) and all(current[k] == latest[k] for k in keys)
        newer = complete and min(stamps) >= week and any(changed.get(k) == current[k] for k in keys)
        if not complete:
            cot = "COT unavailable"
        else:
            label = "Newer COT" if newer and signature not in seen else "COT"
            if len(keys) > 1:
                label += " (FX legs)"
            cot = label + " " + "/".join(sorted(set(stamps)))
        if (s.get("calendar_blackout") or {}).get("cot_suppressed"):
            cot += " | COT filter active"
        name = (s.get("display_name") or symbol).split()[0]
        row = f"{name} {s['direction'].upper()} | {cot}\n{level_text(s)}"
        flagged.append((newer, signature, row))
    flagged.sort(key=lambda item: not item[0])
    lines = []
    if flagged:
        prefix = "WEEKEND " if day.weekday() >= 5 else ""
        lines = [prefix + "REVIEW ONLY | No replacements"]
        for _, signature, text in flagged:
            lines.append(text)
            seen.add(signature)
    return lines, dict(week=week, latest=latest, changed=changed, seen=sorted(seen))
