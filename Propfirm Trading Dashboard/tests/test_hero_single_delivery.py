import json
from datetime import datetime, timezone

import goat_hero
import send_discord as sender


def test_one_chart_across_reruns_and_new_order_ids(tmp_path, monkeypatch):
    def setup(key, score):
        return dict(symbol="TEST", direction="long", entry_price=100, stop_price=98,
                    current_price=101, targets=[102, 104], order_type="limit",
                    setup_key=key, composite=score, hero=True, hero_watch=True,
                    paper_trade_id=key + "1")
    first, second = setup("zone-A", 9), setup("zone-B", 8)
    scan = dict(scan_time=datetime.now(timezone.utc).isoformat(), signals=[second, first],
                account={"goat_hero": {}}, pending_orders=[], positions=[])
    scanfile, statefile = tmp_path/"scan.json", tmp_path/"state.json"
    statefile.write_text(json.dumps({"hero_announced": []}))
    monkeypatch.setattr(sender, "build_signals_messages", lambda _, ss: [
        {"content": sender._format_signal_block(s, 7), "image_path": "test-chart", "images": []}
        for s in ss])
    monkeypatch.setattr(sender, "_cleanup_images", lambda _: None)
    sent = []
    def post(url, content, **kw):
        sent.append((content, kw))
        return True
    monkeypatch.setattr(sender, "post_to_discord", post)
    args = ["--input", str(scanfile), "--state", str(statefile), "--webhook-url", "fake",
            "--now", "2026-11-13T15:00:00Z"]
    scanfile.write_text(json.dumps(scan))
    assert sender.main(args) == sender.main(args) == 0
    assert len(sent) == 1 and "WATCH ONLY" in sent[0][0]
    assert "no lot size" in sent[0][0] and sent[0][1]["attempts"] == 1
    assert goat_hero.prior_alerts(statefile) == {"zone-A"}
    first["paper_trade_id"] = "replacement-order-id"
    scan.update(scan_time="next-hour", signals=[first])
    scanfile.write_text(json.dumps(scan))
    assert sender.main(args) == 0 and len(sent) == 1


def test_watch_only_tracks_valid_untriggered_levels():
    s = dict(entry_price=100, stop_price=98, current_price=101, targets=[102, 104],
             direction="long", order_type="limit")
    assert goat_hero.watch_levels(s)
    for change in [dict(current_price=99), dict(stop_price=101),
                   dict(targets=[102, 96]), dict(current_price=float("nan"))]:
        assert not goat_hero.watch_levels({**s, **change})

