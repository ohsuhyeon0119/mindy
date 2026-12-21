"""LLM 없이 도는 부분의 테스트: 버스의 구독·순서·재시도, 알림 정책, 스케줄러, 가명 처리."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from mindy.config import load_config
from mindy.core.clock import VirtualClock, iso
from mindy.ports import RawMessage
from mindy.services import build_services

KST = ZoneInfo("Asia/Seoul")


@pytest.fixture
def S(tmp_path):
    cfg = load_config(data_dir=tmp_path)
    s = build_services(cfg, VirtualClock(datetime(2026, 12, 10, 12, 0, tzinfo=KST)))
    s.people.upsert("p_partner", display_name="지은", aliases=["지은이"], relation="연인")
    s.people.upsert("p_friend", display_name="현우", relation="친구", cadence_days=21)
    yield s
    s.db.close()


def _prop(S, person="p_partner", status="PROPOSED"):
    return S.proposals.create(person_id=person, topic="t", kind="plan", title="제목", status=status, body={"summary": "s"}, source="test")


def test_fanout_and_conditional_subscription(S):
    e = S.bus.publish("MessagesReceived", source="collector", subject="p_partner", payload={})
    rows = S.db.all("SELECT consumer FROM deliveries WHERE event_id=?", (e.event_id,))
    assert {r["consumer"] for r in rows} == {"human_modeling"}          # 열린 제안이 없으면 proposal 은 받지 않는다
    _prop(S)
    e2 = S.bus.publish("MessagesReceived", source="collector", subject="p_partner", payload={})
    rows = S.db.all("SELECT consumer FROM deliveries WHERE event_id=?", (e2.event_id,))
    assert {r["consumer"] for r in rows} == {"human_modeling", "proposal"}


def test_order_within_subject_and_independent_ack(S):
    _prop(S); _prop(S, "p_friend")
    a = S.bus.publish("MemoryUpdated", source="t", subject="p_partner")
    b = S.bus.publish("MemoryUpdated", source="t", subject="p_partner")
    c = S.bus.publish("MemoryUpdated", source="t", subject="p_friend")
    d1 = S.bus.claim("proposal")
    d2 = S.bus.claim("proposal")
    assert (d1.event.event_id, d2.event.event_id) == (a.event_id, c.event_id)   # 같은 사람의 b 는 a 가 끝날 때까지 기다린다
    assert S.bus.claim("proposal") is None
    S.bus.ack(d1)
    assert S.bus.claim("proposal").event.event_id == b.event_id


def test_retry_then_fail(S):
    S.bus.publish("WatchDue", source="t", subject="w1", payload={"watch_id": "w1"})
    for attempt in range(S.cfg.runtime.max_attempts):
        d = S.bus.claim("web_monitoring")
        assert d and d.attempts == attempt + 1
        S.bus.fail(d, "boom")
        S.clock.advance(seconds=600)
    assert S.bus.claim("web_monitoring") is None
    assert S.db.one("SELECT status FROM deliveries")["status"] == "FAILED"


def test_dedupe_key(S):
    assert S.bus.publish("SilenceDetected", source="t", subject="p_friend", dedupe_key="k1") is not None
    assert S.bus.publish("SilenceDetected", source="t", subject="p_friend", dedupe_key="k1") is None


def test_proposal_version_guard(S):
    p = _prop(S)
    p2 = S.proposals.update(p["proposal_id"], base_version=1, source="t", body={"summary": "바뀜"}, change_summary="x")
    assert p2["version"] == 2
    with pytest.raises(Exception):
        S.proposals.update(p["proposal_id"], base_version=1, source="t", body={"summary": "낡은 수정"})


def test_notification_stage_dedupe_and_merge(S):
    p = _prop(S)["proposal_id"]
    S.messages.add(source="t", person_id="p_partner", sender="other", ts=S.clock.now(), text="hi")
    n1 = S.notifications.request(proposal_id=p, stage="new", urgency="normal", title="A", body="", reason="")
    assert S.notifications.decide(n1) == "HELD"                         # 방금 대화가 있었으므로 보류
    n2 = S.notifications.request(proposal_id=p, stage="ready", urgency="normal", title="B", body="", reason="")
    S.notifications.decide(n2)
    held = S.db.all("SELECT * FROM notifications WHERE status='HELD'")
    assert len(held) == 1 and held[0]["stage"] == "ready" and held[0]["title"] == "B"   # 하나로 합쳐지고 뒤 단계가 남는다
    S.clock.advance(seconds=S.cfg.notification.settle_seconds + 1)
    S.notifications.release_due()
    assert len(S.notifier.sent) == 1
    n3 = S.notifications.request(proposal_id=p, stage="ready", urgency="normal", title="C", body="", reason="")
    assert S.notifications.decide(n3) == "SUPPRESSED"                   # 같은 단계는 한 번만
    assert S.notifier.sent[0]["lockscreen"] == S.cfg.notification.lockscreen["ready"]


def test_notification_quiet_hours_cap_and_snooze(S):
    S.clock.set(datetime(2026, 12, 10, 23, 30, tzinfo=KST))
    p = _prop(S)["proposal_id"]
    n = S.notifications.request(proposal_id=p, stage="new", urgency="high", title="A", body="", reason="")
    assert S.notifications.decide(n) == "HELD"
    assert S.db.one("SELECT send_after FROM notifications WHERE id=?", (n,))["send_after"].startswith("2026-12-11T08:00")
    S.clock.set(datetime(2026, 12, 11, 8, 0, tzinfo=KST)); S.notifications.release_due()
    assert len(S.notifier.sent) == 1
    for i in range(S.cfg.notification.daily_cap):
        q = _prop(S)["proposal_id"]
        S.notifications.decide(S.notifications.request(proposal_id=q, stage="new", urgency="normal", title=str(i), body="", reason=""))
    assert len(S.notifier.sent) == S.cfg.notification.daily_cap         # 하루 한도를 넘은 것은 홈에만 남는다
    S.clock.advance(days=1)
    r = _prop(S)["proposal_id"]
    S.proposals.snooze(r, iso(S.clock.now() + timedelta(days=2)))
    assert S.notifications.decide(S.notifications.request(proposal_id=r, stage="new", urgency="normal", title="s", body="", reason="")) == "SUPPRESSED"


def test_collector_pseudonymizes_batches_and_ignores_unknown_rooms(S):
    now = S.clock.now()
    S.inbox.push_message(RawMessage("mocktalk", "지은", "other", now, "지은이 번호는 010-1234-5678 이야"))
    S.inbox.push_message(RawMessage("mocktalk", "모르는방", "other", now, "광고"))
    S.scheduler.tick()
    assert S.bus.log() == []                                            # 아직 대화가 잠잠해지지 않았다
    S.clock.advance(seconds=S.cfg.collector.batch_quiet_seconds + 1)
    S.scheduler.tick()
    assert [e.type for e in S.bus.log()] == ["MessagesReceived"]
    rows = S.messages.read("p_partner")
    assert len(rows) == 1 and "지은" not in rows[0]["text"] and "010" not in rows[0]["text"] and "p_partner" in rows[0]["text"]


def test_scheduler_checks_silence_and_watch_prefilter(S):
    S.world.save({"listings": [{"id": "L1", "title": "Post Malone 내한", "body": "", "published": False, "prices": {}, "stock": {}}]})
    S.checks.schedule(person_id="p_partner", topic="exam", objective="안부", due_at=S.clock.now() + timedelta(hours=1), proposal_id=None)
    S.messages.add(source="t", person_id="p_friend", sender="other", ts=S.clock.now() - timedelta(days=30), text="잘 지내", msg_id="m_old")
    S.db.run("UPDATE messages SET batch_id='b0'")
    w, _ = S.watches.register(person_id="p_partner", topic="pm", objective="Post Malone 국내 공연", sources=["livestage"],
                              queries=["Post Malone"], interval_hours=None, proposal_id=None)
    S.scheduler.tick()
    types = [e.type for e in S.bus.log()]
    assert types == ["SilenceDetected"]                                 # 목록형 정보원에 새 항목이 없으면 Watch 는 에이전트를 깨우지 않는다
    S.clock.advance(hours=13)
    S.world.mutate(lambda d: d["listings"][0].update(published=True))
    S.scheduler.tick()
    types = [e.type for e in S.bus.log()]
    assert types.count("CheckDue") == 1 and types.count("WatchDue") == 1 and types.count("SilenceDetected") == 1
    S.clock.advance(days=1); S.scheduler.tick()
    assert [e.type for e in S.bus.log()].count("SilenceDetected") == 1  # 조용한 기간마다 한 번


def test_reject_is_applied_before_any_agent_runs(S):
    p = _prop(S)["proposal_id"]
    S.inbox.reject(p, "선물은 부담스러워해")
    assert S.proposals.get(p)["status"] == "REJECTED"
    types = [e.type for e in S.bus.log()]
    assert "UserDecision" in types and "UpdateMemory" in types


@pytest.mark.asyncio
async def test_record_shows_actual_actions_when_final_model_report_says_ignore(S):
    import asyncio
    import json

    from mindy.agents.consumers import ProposalConsumer
    from mindy.agents.schemas import Decision

    class Graph:
        async def ainvoke(self, inp, context, config):
            proposal = _prop(S)
            S.notifications.request(proposal_id=proposal["proposal_id"], stage="new", urgency="normal",
                                    title="제안", body="", reason="")
            return {"messages": [], "structured_response": Decision(decisions=["IGNORE"], reason="추가 변경은 없다")}

    S.bus.publish("WatchHit", source="test", subject="p_partner")
    delivery = S.bus.claim("proposal")
    await ProposalConsumer("proposal", Graph(), S, asyncio.Semaphore(1)).handle(delivery)
    record = json.loads(S.db.one("SELECT result FROM agent_runs WHERE event_id=?", (delivery.event.event_id,))["result"])
    assert record["decisions"] == ["IGNORE"]
    assert {e["type"] for e in record["observed_events"]} >= {"ProposalCreated", "NotificationRequested"}
    assert record["report_conflict"] is True


@pytest.mark.asyncio
async def test_genuine_ignore_is_not_reported_as_a_conflict(S):
    import asyncio
    import json

    from mindy.agents.consumers import ProposalConsumer
    from mindy.agents.schemas import Decision

    class Graph:
        async def ainvoke(self, inp, context, config):
            return {"messages": [], "structured_response": Decision(decisions=["IGNORE"], reason="새로 할 일이 없다")}

    S.bus.publish("WatchHit", source="test", subject="p_partner")
    delivery = S.bus.claim("proposal")
    await ProposalConsumer("proposal", Graph(), S, asyncio.Semaphore(1)).handle(delivery)
    record = json.loads(S.db.one("SELECT result FROM agent_runs WHERE event_id=?", (delivery.event.event_id,))["result"])
    assert record["observed_events"] == []
    assert record["report_conflict"] is False
