"""The cron example and scanner's UTC cadence must stay in sync."""
from pathlib import Path

from sessions import INTERVAL


def test_cron_example_preserves_weekends_and_independent_locks():
    root = Path(__file__).resolve().parents[1]
    rows = [line.split() for line in (root / "crontab.example").read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    scan, touch = rows
    assert INTERVAL == 4 * 3600
    assert scan[:5] == ["0", f"*/{INTERVAL // 3600}", "*", "*", "*"]
    assert touch[:5] == ["*"] * 5
    assert scan[5:7] == touch[5:7] == ["flock", "-n"]
    assert scan[7] != touch[7]
    assert scan[9].endswith("/sessions.py")
    assert touch[8].endswith("/jobs.sh") and touch[9] == "touch"
    launcher = (root / "jobs.sh").read_text()
    assert "--profile funding_swing --no-open --strategy weekly" in launcher
    assert "bernd_touch.py --live" in launcher
