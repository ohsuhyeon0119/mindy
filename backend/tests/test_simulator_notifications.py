import json
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from mindy.adapters.simulator_notifications import SimulatorNotifier
from mindy.config import load_config
from mindy.core.clock import VirtualClock
from mindy.services import build_services


NOTICE = {
    "proposal_id": "prop_123", "lockscreen": "새 제안이 있습니다",
    "title": "지은 님과 공연 이야기", "body": "지은 님이 공연을 기다렸습니다.",
}


def test_simulator_push_respects_lockscreen_privacy_and_records_delivery(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: calls.append((args, kw)))
    notifier = SimulatorNotifier(tmp_path / "outbox.jsonl", generic=True)
    notifier.send(NOTICE)

    args, options = calls[0]
    payload = json.loads(options["input"])
    assert args == ["xcrun", "simctl", "push", "booted", "com.example.mindy", "-"]
    assert payload["aps"]["alert"] == {"title": "새 제안이 있습니다"}
    assert payload["proposal_id"] == "prop_123"
    assert "지은" not in options["input"]
    assert json.loads((tmp_path / "outbox.jsonl").read_text()) == NOTICE


def test_detailed_push_is_explicit_and_send_failures_are_not_recorded(tmp_path, monkeypatch):
    captured = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: captured.append(json.loads(kw["input"])))
    notifier = SimulatorNotifier(tmp_path / "outbox.jsonl", generic=False)
    notifier.send({**NOTICE, "lockscreen": NOTICE["title"]})
    assert captured[0]["aps"]["alert"] == {"title": NOTICE["title"], "body": NOTICE["body"]}

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        notifier.send(NOTICE)
    assert len((tmp_path / "outbox.jsonl").read_text().splitlines()) == 1


def test_policy_dispatches_only_once_for_duplicate_stage(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: calls.append(json.loads(kw["input"])))
    cfg = load_config(data_dir=tmp_path)
    cfg.adapters.notifier = "simulator"
    services = build_services(cfg, VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul"))))
    try:
        services.people.upsert("p_friend", display_name="지은", relation="친구")
        proposal = services.proposals.create(person_id="p_friend", topic="concert", kind="plan", title="공연",
                                             status="PROPOSED", body={"summary": "공연"}, source="test")
        def request():
            return services.notifications.request(proposal_id=proposal["proposal_id"], stage="new", urgency="normal",
                                                  title="공연", body="지은 님의 공연", reason="새 소식")
        assert services.notifications.decide(request()) == "SENT"
        assert services.notifications.decide(request()) == "SUPPRESSED"
        assert len(calls) == 1
        assert calls[0]["proposal_id"] == proposal["proposal_id"]
    finally:
        services.db.close()
