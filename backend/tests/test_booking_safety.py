from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from mindy.adapters.world import World, WorldBooking
from mindy.agents.tools import add_calendar_event, confirm_booking
from mindy.config import load_config
from mindy.core.clock import VirtualClock, iso
from mindy.core.events import RunContext
from mindy.services import build_services


@pytest.fixture
def booking(tmp_path):
    world = World(tmp_path / "world.json")
    world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
    return world, WorldBooking(world)


def approved_context(service, clock, hold, proposal):
    action = {"tool": "confirm_booking", "args": {"hold_id": hold["hold_id"],
              "proposal_id": proposal["proposal_id"], "proposal_version": proposal["version"]},
              "target": {k: hold[k] for k in ("title", "date", "option", "quantity", "unit_price", "total")}}
    service.db.run("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                   ("apr", "session", proposal["proposal_id"], json.dumps([action]), "{}", "PENDING",
                    iso(clock.now()), None, None))
    event = service.inbox.answer_approval("apr", True)
    return SimpleNamespace(context=RunContext(agent="executor", run_id="run", event_id=event.event_id,
        event_type="UserDecision", correlation_id="cor", subject="friend", now=iso(clock.now()), session_id="session"))


def test_confirmation_without_approval_is_rejected(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1}})
        ctx = RunContext(agent="executor", run_id="run", event_id="event", event_type="UserMessage",
                         correlation_id="cor", subject="friend", now=iso(clock.now()), session_id="session")
        result = confirm_booking(service)(hold["hold_id"], proposal["proposal_id"], proposal["version"],
                                          runtime=SimpleNamespace(context=ctx))
        assert result.startswith("NEEDS_REAPPROVAL")
        assert service.world.load()["bookings"] == []
    finally:
        service.db.close()


def test_denial_event_cannot_authorize_confirmation(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1}})
        action = {"tool": "confirm_booking", "args": {"hold_id": hold["hold_id"], "proposal_id": proposal["proposal_id"], "proposal_version": 1},
                  "target": {k: hold[k] for k in ("title", "date", "option", "quantity", "unit_price", "total")}}
        service.db.run("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                       ("apr", "session", proposal["proposal_id"], json.dumps([action]), "{}", "PENDING", iso(clock.now()), None, None))
        event = service.inbox.answer_approval("apr", False)
        ctx = RunContext(agent="executor", run_id="run", event_id=event.event_id, event_type="UserDecision",
                         correlation_id="cor", subject="friend", now=iso(clock.now()), session_id="session")
        result = confirm_booking(service)(hold["hold_id"], proposal["proposal_id"], 1, runtime=SimpleNamespace(context=ctx))
        assert result.startswith("NEEDS_REAPPROVAL")
        assert service.world.load()["bookings"] == []
    finally:
        service.db.close()


@pytest.mark.parametrize("quantity", [0, -1, True])
def test_invalid_quantity_cannot_create_hold_or_change_stock(booking, quantity):
    world, api = booking
    with pytest.raises(ValueError):
        api.hold("event", "일반", quantity)
    assert world.load()["holds"] == []
    assert world.load()["listings"][0]["stock"]["일반"] == 1


def test_stock_is_checked_again_at_confirmation(booking):
    world, api = booking
    first = api.hold("event", "일반", 1)
    second = api.hold("event", "일반", 1)
    receipt = api.confirm(first["hold_id"])
    with pytest.raises(ValueError):
        api.confirm(second["hold_id"])
    assert api.confirm(first["hold_id"]) == receipt
    state = world.load()
    assert state["listings"][0]["stock"]["일반"] == 0
    assert len(state["bookings"]) == 1


def test_separate_virtual_worlds_do_not_share_missing_collections(tmp_path):
    first = World(tmp_path / "first.json")
    second = World(tmp_path / "second.json")
    listing = {"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}
    first.save({"listings": [listing]})
    second.save({"listings": [listing]})
    WorldBooking(first).hold("event", "일반", 1)
    assert len(first.load()["holds"]) == 1
    assert second.load()["holds"] == []
    assert World(tmp_path / "third.json").load()["holds"] == []


def test_a_rejected_approval_cannot_be_approved_later(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.db.run(
            "INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
            ("apr_1", "session", None, "[]", "{}", "PENDING", iso(clock.now()), None, None),
        )
        service.inbox.answer_approval("apr_1", False, "진행하지 않음")
        with pytest.raises(ValueError):
            service.inbox.answer_approval("apr_1", True)
        assert service.db.one("SELECT status FROM approvals WHERE approval_id='apr_1'")["status"] == "DENIED"
        decisions = [e.payload["decision"] for e in service.bus.log() if e.type == "UserDecision"]
        assert decisions == ["deny"]
        assert service.world.load()["bookings"] == []
    finally:
        service.db.close()


def test_simultaneous_approval_and_denial_record_only_one_decision(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        for i in range(20):
            approval_id = f"apr_{i}"
            service.db.run("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                           (approval_id, "session", None, "[]", "{}", "PENDING", iso(clock.now()), None, None))
            barrier = Barrier(2)

            def decide(approved):
                barrier.wait()
                try:
                    service.inbox.answer_approval(approval_id, approved)
                    return True
                except ValueError:
                    return False

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(decide, [True, False]))
            assert sum(results) == 1
            events = [e for e in service.bus.log() if e.type == "UserDecision" and e.payload.get("approval_id") == approval_id]
            assert len(events) == 1
            status = service.db.one("SELECT status FROM approvals WHERE approval_id=?", (approval_id,))["status"]
            assert events[0].payload["decision"] == ("approve" if status == "APPROVED" else "deny")
    finally:
        service.db.close()


def test_approval_is_not_recorded_if_decision_event_cannot_be_written(tmp_path, monkeypatch):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.db.run("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                       ("apr", "session", None, "[]", "{}", "PENDING", iso(clock.now()), None, None))

        def fail(*args, **kwargs):
            raise RuntimeError("event store unavailable")

        monkeypatch.setattr(service.bus, "publish", fail)
        with pytest.raises(RuntimeError):
            service.inbox.answer_approval("apr", True)
        row = service.db.one("SELECT status,decided_at FROM approvals WHERE approval_id='apr'")
        assert row == {"status": "PENDING", "decided_at": None}
    finally:
        service.db.close()


def test_confirmation_failure_is_recorded_without_booking(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(
            person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1}},
        )
        runtime = approved_context(service, clock, hold, proposal)
        service.world.mutate(lambda world: world["listings"][0]["stock"].update({"일반": 0}))
        result = confirm_booking(service)(hold["hold_id"], proposal["proposal_id"], proposal["version"],
                                          runtime=runtime)
        assert result.startswith("실패:")
        assert service.world.load()["bookings"] == []
        assert service.db.one("SELECT status FROM executions WHERE step='confirm_booking'")["status"] == "FAILED"
        assert any(e.type == "ExecutionFailed" for e in service.bus.log())
    finally:
        service.db.close()


def test_replayed_confirmation_does_not_repeat_completion_or_notification(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "date": "2026-12-20T12:00",
                                          "prices": {"일반": 12000}, "stock": {"일반": 2}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(
            person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1}},
        )
        runtime = approved_context(service, clock, hold, proposal)
        confirm = confirm_booking(service)
        first = confirm(hold["hold_id"], proposal["proposal_id"], proposal["version"], runtime=runtime)
        second = confirm(hold["hold_id"], proposal["proposal_id"], proposal["version"], runtime=runtime)
        assert first == second
        assert len(service.world.load()["bookings"]) == 1
        assert len([e for e in service.bus.log() if e.type == "ExecutionCompleted"]) == 1
        assert len(service.db.all("SELECT id FROM notifications WHERE stage='result'")) == 1
    finally:
        service.db.close()


def test_replayed_calendar_registration_does_not_duplicate_event(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.db.run("INSERT INTO executions(session_id,proposal_id,step,status,detail,at) VALUES(?,?,?,?,?,?)",
                       ("session", "proposal", "confirm_booking", "CONFIRMED", "{}", iso(clock.now())))
        ctx = RunContext(agent="executor", run_id="run", event_id="event", event_type="UserDecision",
                         correlation_id="cor", subject="friend", now=iso(clock.now()), session_id="session")
        add = add_calendar_event(service)
        args = {"title": "전시", "start": "2026-12-20T12:00", "end": "2026-12-20T13:00",
                "proposal_id": "proposal", "runtime": SimpleNamespace(context=ctx)}
        assert add(**args) == add(**args)
        assert len(service.world.load()["calendar"]) == 1
    finally:
        service.db.close()


@pytest.mark.parametrize("change", ["update", "reject", "stop"])
def test_changed_or_cancelled_request_cannot_confirm(tmp_path, change):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(
            person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1}},
        )
        runtime = approved_context(service, clock, hold, proposal)
        if change == "update":
            service.proposals.update(proposal["proposal_id"], base_version=1, source="user", body={"summary": "수정"})
        elif change == "reject":
            service.inbox.reject(proposal["proposal_id"])
        else:
            service.inbox.stop("session")
        result = confirm_booking(service)(hold["hold_id"], proposal["proposal_id"], proposal["version"],
                                          runtime=runtime)
        assert result.startswith("STOPPED_BY_USER" if change == "stop" else "NEEDS_REAPPROVAL")
        assert service.world.load()["bookings"] == []
        assert service.world.load()["calendar"] == []
    finally:
        service.db.close()


def test_changed_held_price_cannot_confirm_an_old_proposal(tmp_path):
    clock = VirtualClock(datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Seoul")))
    service = build_services(load_config(data_dir=tmp_path), clock)
    try:
        service.world.save({"listings": [{"id": "event", "title": "전시", "prices": {"일반": 12000}, "stock": {"일반": 1}}]})
        hold = service.booking.hold("event", "일반", 1)
        proposal = service.proposals.create(
            person_id="friend", topic="outing", kind="plan", title="전시", status="READY", source="test",
            body={"execution": {"listing_id": "event", "option": "일반", "quantity": 1,
                                "unit_price": 12000, "total": 12000}},
        )
        runtime = approved_context(service, clock, hold, proposal)
        service.world.mutate(lambda w: w["holds"][0].update({"unit_price": 18000, "total": 18000}))
        result = confirm_booking(service)(hold["hold_id"], proposal["proposal_id"], proposal["version"],
                                          runtime=runtime)
        assert result.startswith("NEEDS_REAPPROVAL")
        assert service.world.load()["bookings"] == []
    finally:
        service.db.close()
