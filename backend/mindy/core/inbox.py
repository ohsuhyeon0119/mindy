"""앱 쪽 입구. 사용자의 입력과 결정은 여기로 들어온다.

거절·미루기·중지처럼 반드시 반영되어야 하는 것은 여기서 규칙으로 먼저 처리하고, 그다음 이벤트를 낸다.
"""
from __future__ import annotations

from typing import Any

from mindy.core.bus import Bus
from mindy.core.clock import Clock, iso
from mindy.core.db import Database
from mindy.core.events import Envelope
from mindy.ports import RawMessage
from mindy.stores.people import PeopleStore, PreferenceStore
from mindy.stores.proposals import ProposalStore


def _ro(word: str) -> str:
    """'로/으로'. 받침이 없거나 ㄹ 받침이면 '로'."""
    last = ord(word.rstrip(" )")[-1:] or "가")
    if not 0xAC00 <= last <= 0xD7A3:
        return "(으)로"
    return "로" if (last - 0xAC00) % 28 in (0, 8) else "으로"


class Inbox:
    def __init__(self, db: Database, bus: Bus, clock: Clock, people: PeopleStore, prefs: PreferenceStore,
                 proposals: ProposalStore, message_sources: dict) -> None:
        self.db, self.bus, self.clock = db, bus, clock
        self.people, self.prefs, self.proposals, self.message_sources = people, prefs, proposals, message_sources

    def push_message(self, raw: RawMessage, via: str = "queue") -> None:
        self.message_sources[via].push(raw)

    def profile(self, person_id: str, **fields: Any) -> Envelope:
        self.people.upsert(person_id, **fields)
        public = {k: v for k, v in fields.items() if k not in ("display_name", "aliases")}
        return self.bus.publish("ProfileChanged", source="app", subject=person_id, payload={"person_id": person_id, **public})

    def user_message(self, session_id: str, text: str) -> Envelope:
        self.db.run("INSERT INTO chat_messages(session_id,role,text,at) VALUES(?,?,?,?)",
                    (session_id, "user", text, iso(self.clock.now())))
        return self.bus.publish("UserMessage", source="app", subject=session_id, payload={"session_id": session_id, "text": text})

    def choose(self, proposal_id: str, ref: str) -> dict:
        """제안에 붙은 후보 중 하나를 사용자가 골랐다. 판단이 필요 없는 일이라 규칙으로 반영한다."""
        prop = self.proposals.get(proposal_id)
        choices = (prop or {}).get("body", {}).get("choices")
        option = next((o for o in (choices or {}).get("options", []) if o["ref"] == ref), None)
        if option is None:
            raise ValueError(f"그 제안에 없는 후보입니다: {ref}")
        self.proposals.decide(proposal_id, actor="user", decision="CHOSE", reason=f"{choices['label']}: {option['title']}")
        return self.proposals.update(proposal_id, base_version=prop["version"], source="user",
                                     body={"choices": {**choices, "selected": ref}},
                                     change_summary=f"{choices['label']}: {option['title']}{_ro(option['title'])} 고르셨습니다.")

    def reject(self, proposal_id: str, reason: str = "") -> Envelope:
        prop = self.proposals.close(proposal_id, outcome="REJECTED", reason=reason or "사유 없음", source="user")
        env = self.bus.publish("UserDecision", source="app", subject=prop["person_id"],
                               payload={"decision": "reject", "proposal_id": proposal_id, "reason": reason})
        if reason:      # 사유에 오래 갈 사실이 있으면 기억에 남도록 Human Modeling 에게 넘긴다
            self.bus.publish("UpdateMemory", source="app", subject=prop["person_id"], cause=env, payload={
                "person_id": prop["person_id"], "origin": "proposal_rejected",
                "statement": f"사용자가 제안 '{prop['title']}' 을 거절했다. 사유: {reason}"})
        return env

    def snooze(self, proposal_id: str, until: str) -> Envelope:
        prop = self.proposals.get(proposal_id)
        self.proposals.snooze(proposal_id, until)
        self.proposals.decide(proposal_id, actor="user", decision="SNOOZED", reason=f"until {until}")
        return self.bus.publish("UserDecision", source="app", subject=prop["person_id"],
                                payload={"decision": "snooze", "proposal_id": proposal_id, "until": until})

    def undo_snooze(self, proposal_id: str) -> Envelope:
        prop = self.proposals.get(proposal_id)
        self.proposals.snooze(proposal_id, None)
        self.proposals.decide(proposal_id, actor="user", decision="SNOOZE_UNDONE", reason=None)
        return self.bus.publish("UserDecision", source="app", subject=prop["person_id"],
                                payload={"decision": "undo_snooze", "proposal_id": proposal_id})

    def stop(self, session_id: str) -> Envelope:
        """실행 중지. 대기열을 거치지 않고 바로 표시해, 실행 도구가 다음 단계 전에 멈춘다."""
        self.db.run("INSERT INTO session_flags(session_id,stop_requested) VALUES(?,1)"
                    " ON CONFLICT(session_id) DO UPDATE SET stop_requested=1", (session_id,))
        return self.bus.publish("UserDecision", source="app", subject=session_id, payload={"decision": "stop", "session_id": session_id})

    def answer_approval(self, approval_id: str, approve: bool, note: str = "") -> Envelope:
        with self.db.tx():
            row = self.db.one("SELECT * FROM approvals WHERE approval_id=?", (approval_id,))
            if row is None or row["status"] != "PENDING":
                raise ValueError(f"대기 중인 승인 요청이 아닙니다: {approval_id}")
            self.db.run("UPDATE approvals SET status=?, decided_at=?, note=? WHERE approval_id=?",
                        ("APPROVED" if approve else "DENIED", iso(self.clock.now()), note, approval_id))
            return self.bus.publish("UserDecision", source="app", subject=row["session_id"], payload={
                "decision": "approve" if approve else "deny", "approval_id": approval_id, "session_id": row["session_id"], "note": note})
