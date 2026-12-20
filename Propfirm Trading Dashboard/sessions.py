"""UTC boundaries for the Bernd scanner. Oracle cron runs at 0 */4 * * *."""
from datetime import datetime, timezone
import os
from pathlib import Path

INTERVAL = 4 * 3600
GRACE = 2 * 3600


def next_start(now):
    slot = int(now.timestamp()) // INTERVAL + 1
    return datetime.fromtimestamp(slot * INTERVAL, timezone.utc)


def missed(saved, now):
    """Hold first-touch alerts when the latest scan is over two hours late."""
    last_required = ((now - GRACE) // INTERVAL) * INTERVAL
    return not last_required <= saved <= now


if __name__ == "__main__":
    # Cron owns the trigger. A delayed launch must not silently skip its slot.
    print(f"{datetime.now(timezone.utc).isoformat()} starting Bernd 4h scan", flush=True)
    cmd = str(Path(__file__).resolve().parent / "jobs.sh")
    os.execv(cmd, [cmd, "scan"])
