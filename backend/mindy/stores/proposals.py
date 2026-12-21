"""Proposal: 버전이 있는 도메인 객체. 상태 변경과 이벤트 기록은 한 트랜잭션이다."""
from __future__ import annotations

import json
import uuid
from typing import Any

from mindy.core.bus import Bus
from mindy.core.clock import Clock, iso
from mindy.core.db import Database, dumps

OPEN = ("PROPOSED", "READY", "EXECUTING")
CLOSED = ("COMPLETED", "RESOLVED", "CANCELLED", "REJECTED")


class VersionConflict(Exception):
    pass


class ProposalStore:
    def __init__(self, db: Database, bus: Bus, clock: Clock) -> None:
        self.db, self.bus, self.clock = db, bus, clock

    def create(self, *, person_id: str, topic: str, kind: str, title: str, status: str, body: dict, source: str) -> dict:
        pid, now = f"prop_{uuid.uuid4().hex[:6]}", iso(self.clock.now())
        with self.db.tx() as c:
            c.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (pid, person_id, topic, kind, title, status, 1, dumps(body), None, now, now))
            c.execute("INSERT INTO proposal_versions VALUES(?,?,?,?,?,?)", (pid, 1, dumps(body), "처음 만든 제안", now, None))
            self.bus.publish("ProposalCreated", source=source, subject=person_id,
                             payload={"proposal_id": pid, "version": 1, "status": status, "title": title})
        return self.get(pid)

    def update(self, proposal_id: str, *, base_version: int, source: str, title: str | None = None,
               status: str | None = None, body: dict | None = None, change_summary: str = "") -> dict:
        now = iso(self.clock.now())
        with self.db.tx() as c:
            cur = self.get(proposal_id)
            if cur is None:
                raise KeyError(proposal_id)
            if cur["version"] != base_version:
                raise VersionConflict(f"{proposal_id} 는 v{cur['version']} 입니다. v{base_version} 기준 수정은 거부됩니다. 다시 읽으세요.")
            if cur["status"] in CLOSED:
                raise VersionConflict(f"{proposal_id} 는 이미 {cur['status']} 로 끝났습니다.")
            new_body = {**cur["body"], **(body or {})}
            content_changed = new_body != cur["body"] or (title and title != cur["title"])
            version = cur["version"] + 1 if content_changed else cur["version"]
            c.execute("UPDATE proposals SET title=?, status=?, version=?, body=?, updated_at=? WHERE proposal_id=?",
                      (title or cur["title"], status or cur["status"], version, dumps(new_body), now, proposal_id))
            if content_changed:
                c.execute("INSERT INTO proposal_versions VALUES(?,?,?,?,?,?)",
                          (proposal_id, version, dumps(new_body), change_summary, now, None))
            self.bus.publish("ProposalUpdated", source=source, subject=cur["person_id"],
                             payload={"proposal_id": proposal_id, "version": version, "status": status or cur["status"],
                                      "change_summary": change_summary})
        return self.get(proposal_id)

    def close(self, proposal_id: str, *, outcome: str, reason: str, source: str) -> dict:
        assert outcome in CLOSED, outcome
        with self.db.tx() as c:
            cur = self.get(proposal_id)
            if cur is None:
                raise KeyError(proposal_id)
            if cur["status"] in CLOSED:
                return cur
            c.execute("UPDATE proposals SET status=?, updated_at=? WHERE proposal_id=?",
                      (outcome, iso(self.clock.now()), proposal_id))
            self.decide(proposal_id, actor=source, decision=outcome, reason=reason)
            self.bus.publish("ProposalResolved", source=source, subject=cur["person_id"],
                             payload={"proposal_id": proposal_id, "outcome": outcome, "reason": reason})
        return self.get(proposal_id)

    def set_status(self, proposal_id: str, status: str) -> None:
        self.db.run("UPDATE proposals SET status=?, updated_at=? WHERE proposal_id=?",
                    (status, iso(self.clock.now()), proposal_id))

    def snooze(self, proposal_id: str, until: str | None) -> None:
        self.db.run("UPDATE proposals SET snoozed_until=? WHERE proposal_id=?", (until, proposal_id))

    def decide(self, proposal_id: str, *, actor: str, decision: str, reason: str | None) -> None:
        self.db.run("INSERT INTO proposal_decisions(proposal_id,at,actor,decision,reason) VALUES(?,?,?,?,?)",
                    (proposal_id, iso(self.clock.now()), actor, decision, reason))

    def get(self, proposal_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM proposals WHERE proposal_id=?", (proposal_id,))
        if not row:
            return None
        row["body"] = json.loads(row["body"])
        row["decisions"] = self.db.all("SELECT at,actor,decision,reason FROM proposal_decisions WHERE proposal_id=? ORDER BY id",
                                       (proposal_id,))
        return row

    def versions(self, proposal_id: str) -> list[dict]:
        return self.db.all("SELECT version,change_summary,created_at FROM proposal_versions WHERE proposal_id=? ORDER BY version",
                           (proposal_id,))

    def list(self, *, person_id: str | None = None, include_closed: bool = False) -> list[dict]:
        sql, p = "SELECT proposal_id FROM proposals WHERE 1=1", []
        if person_id:
            sql, p = sql + " AND person_id=?", p + [person_id]
        if not include_closed:
            sql += f" AND status IN ({','.join(repr(s) for s in OPEN)})"
        return [self.get(r["proposal_id"]) for r in self.db.all(sql + " ORDER BY created_at", tuple(p))]

    def has_open(self, person_id: str) -> bool:
        return bool(self.list(person_id=person_id))
