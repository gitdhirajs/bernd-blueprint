"""A new scan can show the same levels again without sending another chart."""
import json

import funding_swing
import send_discord as sender


def test_one_chart_across_retries_and_changed_order_ids(tmp_path, monkeypatch):
    def setup(key, score):
        return dict(symbol="TEST", direction="long", entry_price=100, stop_price=98,
                    current_price=101, targets=[102, 104], order_type="limit",
                    setup_key=key, composite=score, hero=True, hero_watch=True,
                    paper_trade_id=key + "1")

    first, second = setup("zone-A", 9), setup("zone-B", 8)
    scan = dict(scan_time="2026-12-20T12:00:00Z", signals=[second, first],
                account={"funding_swing": {}}, pending_orders=[], positions=[])
    scanfile, statefile = tmp_path / "scan.json", tmp_path / "state.json"
    statefile.write_text(json.dumps({"hero_announced": []}))
    monkeypatch.setattr(sender, "build_signals_messages", lambda _, ss: [
        {"content": sender._format_signal_block(s, 7), "image_path": "test-chart", "images": []}
        for s in ss])
    monkeypatch.setattr(sender, "_cleanup_images", lambda _: None)
    monkeypatch.setattr(sender.time, "sleep", lambda _: None)
    sent = []

    def post(url, content, **kw):
        sent.append((content, kw))
        return True

    monkeypatch.setattr(sender, "post_to_discord", post)
    args = ["--input", str(scanfile), "--state", str(statefile), "--webhook-url", "fake",
            "--now", "2026-12-20T12:30:00Z"]
    scanfile.write_text(json.dumps(scan))
    assert sender.main(args) == sender.main(args) == 0
    assert len(sent) == 2 and "2 setups for review" in sent[0][0]
    assert "WATCH ONLY" in sent[1][0] and "No size or broker order" in sent[1][0]
    assert sent[1][1]["attempts"] == 1
    assert funding_swing.prior_alerts(statefile) == {"zone-A"}

    first["paper_trade_id"] = "replacement-order-id"
    scan.update(scan_time="2026-12-20T16:00:00Z", signals=[first])
    args[-1] = "2026-12-20T16:30:00Z"
    scanfile.write_text(json.dumps(scan))
    assert sender.main(args) == 0
    assert len(sent) == 3 and "1 setup for review" in sent[2][0]
    assert "0 new alerts" in sent[2][0] and "Entry 100.000" in sent[2][0]
    assert sum(bool(kw.get("image_path")) for _, kw in sent) == 1


def test_watch_only_requires_valid_untriggered_levels():
    s = dict(entry_price=100, stop_price=98, current_price=101, targets=[102, 104],
             direction="long", order_type="limit")
    assert funding_swing.watch_levels(s)
    for change in [dict(current_price=99), dict(stop_price=101),
                   dict(targets=[102, 96]), dict(current_price=float("nan"))]:
        assert not funding_swing.watch_levels({**s, **change})
