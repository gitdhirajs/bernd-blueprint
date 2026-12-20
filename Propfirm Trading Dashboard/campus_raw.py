"""Campus RAW. Use Bernd's published Legacy futures-only rows, not the 0–100 index."""
from datetime import date
from math import isfinite
from statistics import mean

FIELDS = ("comm_net", "lspec_net", "sspec_net")
LEGS = {"EUR":"EURUSD=X","GBP":"GBPUSD=X","AUD":"AUDUSD=X","NZD":"NZDUSD=X",
        "CAD":"USDCAD=X","CHF":"USDCHF=X","JPY":"USDJPY=X"}
OVERRIDE = {"HG":"085692","LBR":"058644","GOLD":"088691","XAUUSD":"088691",
            "GC":"088691","MGC":"088691","SILVER":"084691","XAGUSD":"084691","SI":"084691"}

def code(root, manual="", auto=""):
    return manual.strip() or OVERRIDE.get(root.upper().removesuffix("=F"),auto)

def net(row):
    """Accept either the scanner's calculated row or its six raw position counts."""
    if all(f in row for f in FIELDS):
        numbers = [float(row[f]) for f in FIELDS]
    else:
        numbers = [float(row[f+"_long"])-float(row[f+"_short"])
                   for f in ("comm","noncomm","nonrep")]
    if not all(isfinite(n) and n.is_integer() for n in numbers):
        raise ValueError("Incomplete COT counts")
    return tuple(int(v) for v in numbers)

def raw(rows, asof, smoothing=1):
    """Smoothing is over reports. n=1 is the tutorial default. Never clip the actual values."""
    if not isinstance(smoothing,int) or smoothing<1:
        raise ValueError("Invalid smoothing")
    dated = {date.fromisoformat(r["date"][:10]):r for r in rows}
    latest = sorted(d for d in dated if d<=asof)[-smoothing:]
    if len(latest)<smoothing:
        raise ValueError("No current report")
    return latest[-1],tuple(mean(v) for v in zip(*(net(dated[d]) for d in latest)))

def display_line(rows, label, asof):
    try:
        d,vals=raw(rows,asof)
        stale=" · STALE" if (asof-d).days>14 else ""
        return f"{label} {d:%d %b %Y}{stale}  " + " / ".join(f"{v:+,}" for v in vals)
    except (TypeError, KeyError, ValueError, OverflowError):
        return label+" unavailable"

def details(scan, symbol):
    try:
        bank=scan.get("indicators") or {}
        asof=date.fromisoformat(scan["scan_time"][:10])
        sym=symbol.removesuffix("=X")
        if symbol.endswith("=X") and len(sym)==6 and set((sym[:3],sym[3:]))<=LEGS.keys()|{"USD"}:
            groups=[(s+" futures",LEGS[s]) for s in (sym[:3],sym[3:]) if s!="USD"]
        else:
            groups=[(symbol,symbol)]
        lines=[display_line((bank.get(key) or {}).get("cot_report") or [],name,asof)
               for name,key in groups]
        if all(x.endswith(" unavailable") for x in lines):
            return "Campus RAW · no COT data for this instrument"
        return "\n".join(["Campus RAW · futures only · net contracts",
                          "Commercials / Large specs / Small specs", *lines])
    except (AttributeError,TypeError,KeyError,ValueError):
        return "Campus RAW · unavailable"

