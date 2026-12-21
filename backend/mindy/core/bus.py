"""영속 Event/Command 버스. 발행하면 구독자마다 전달 기록이 생기고, 구독자는 자기 몫만 가져가 ACK 한다."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from mindy.config import Config
from mindy.core.clock import Clock, iso
from mindy.core.db import Database, dumps
from mindy.core.events import EVENT_TYPES, Envelope, current_cause

Filter = Callable[[Envelope], bool]


@dataclass(frozen=True)
class Delivery:
    event: Envelope
    consumer: str
    order_key: str
    attempts: int


class Bus:
    def __init__(self, cfg: Config, db: Database, clock: Clock) -> None:
        self.cfg, self.db, self.clock = cfg, db, clock
        self._filters: dict[str, Filter] = {}
        self._order_keys = {n: s.order_key for n, s in cfg.agents.items()}
        for _, sub in cfg.subscriptions():
            if sub.event not in EVENT_TYPES:
                raise ValueError(f"알 수 없는 이벤트를 구독합니다: {sub.event}")

    def register_filter(self, name: str, fn: Filter) -> None:
        self._filters[name] = fn

    # ---- 발행
    def publish(self, type: str, *, source: str, subject: str | None = None, payload: dict[str, Any] | None = None,
                cause: Envelope | None = None, correlation_id: str | None = None, dedupe_key: str | None = None,
                target: str | None = None) -> Envelope | None:
        """이벤트를 기록하고 구독자별 전달을 만든다. dedupe_key 가 이미 있으면 None."""
        kind = EVENT_TYPES[type][0]
        cause = cause or current_cause.get()
        now = iso(self.clock.now())
        env = Envelope(
            event_id=f"evt_{uuid.uuid4().hex[:10]}", kind=kind, type=type, source=source, subject=subject,
            payload=payload or {}, occurred_at=now,
            correlation_id=correlation_id or (cause.correlation_id if cause else f"cor_{uuid.uuid4().hex[:8]}"),
            causation_id=cause.event_id if cause else None,
        )
        with self.db.tx() as c:
            if dedupe_key and c.execute("SELECT 1 FROM events WHERE dedupe_key=?", (dedupe_key,)).fetchone():
                return None
            c.execute(
                "INSERT INTO events(event_id,kind,type,source,subject,payload,occurred_at,correlation_id,causation_id,dedupe_key)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (env.event_id, kind, type, source, subject, dumps(env.payload), now, env.correlation_id,
                 env.causation_id, dedupe_key))
            for consumer, sub in self.cfg.subscriptions():
                if sub.event != type or (target and consumer != target):
                    continue
                if sub.when and not self._filters[sub.when](env):
                    continue
                c.execute(
                    "INSERT OR IGNORE INTO deliveries(event_id,consumer,order_key,status,available_at) VALUES(?,?,?,?,?)",
                    (env.event_id, consumer, self._order_key(consumer, env), "PENDING", now))
        return env

    def _order_key(self, consumer: str, env: Envelope) -> str:
        mode = self._order_keys.get(consumer, "subject")
        if mode == "global":
            return "*"
        if mode == "session":
            return str(env.payload.get("session_id") or env.subject or env.event_id)
        return env.subject or env.event_id

    # ---- 소비
    def claim(self, consumer: str) -> Delivery | None:
        """이 구독자의 다음 전달. 같은 order_key 가 실행 중이거나 앞에 밀린 것이 있으면 건너뛴다."""
        now = self.clock.now()
        with self.db.tx() as c:
            c.execute("UPDATE deliveries SET status='PENDING' WHERE consumer=? AND status='RUNNING' AND lease_until<?",
                      (consumer, iso(now)))
            row = c.execute(
                """SELECT d.*, e.seq FROM deliveries d JOIN events e USING(event_id)
                   WHERE d.consumer=:c AND d.status='PENDING' AND d.available_at<=:now
                     AND NOT EXISTS (SELECT 1 FROM deliveries r WHERE r.consumer=:c AND r.order_key=d.order_key AND r.status='RUNNING')
                     AND NOT EXISTS (SELECT 1 FROM deliveries p JOIN events pe USING(event_id)
                                     WHERE p.consumer=:c AND p.order_key=d.order_key AND p.status='PENDING' AND pe.seq<e.seq)
                   ORDER BY e.seq LIMIT 1""", {"c": consumer, "now": iso(now)}).fetchone()
            if not row:
                return None
            lease = iso(now + timedelta(seconds=self.cfg.runtime.lease_seconds))
            c.execute("UPDATE deliveries SET status='RUNNING', attempts=attempts+1, lease_until=? WHERE event_id=? AND consumer=?",
                      (lease, row["event_id"], consumer))
            return Delivery(self.get(row["event_id"]), consumer, row["order_key"], row["attempts"] + 1)

    def ack(self, d: Delivery) -> None:
        self.db.run("UPDATE deliveries SET status='DONE', lease_until=NULL, error=NULL WHERE event_id=? AND consumer=?",
                    (d.event.event_id, d.consumer))

    def fail(self, d: Delivery, error: str) -> None:
        rt = self.cfg.runtime
        if d.attempts >= rt.max_attempts:
            self.db.run("UPDATE deliveries SET status='FAILED', lease_until=NULL, error=? WHERE event_id=? AND consumer=?",
                        (error[:2000], d.event.event_id, d.consumer))
            return
        backoff = rt.retry_backoff_seconds[min(d.attempts - 1, len(rt.retry_backoff_seconds) - 1)]
        self.db.run("UPDATE deliveries SET status='PENDING', lease_until=NULL, error=?, available_at=? WHERE event_id=? AND consumer=?",
                    (error[:2000], iso(self.clock.now() + timedelta(seconds=backoff)), d.event.event_id, d.consumer))

    # ---- 조회
    def get(self, event_id: str) -> Envelope:
        return _env(self.db.one("SELECT * FROM events WHERE event_id=?", (event_id,)))

    def pending(self) -> int:
        """지금 처리할 수 있거나 처리 중인 전달 수."""
        return self.db.one("SELECT COUNT(*) n FROM deliveries WHERE status='RUNNING' OR (status='PENDING' AND available_at<=?)",
                           (iso(self.clock.now()),))["n"]

    def find(self, *, types: list[str], correlation_id: str, after_seq: int = 0) -> Envelope | None:
        marks = ",".join("?" * len(types))
        row = self.db.one(f"SELECT * FROM events WHERE correlation_id=? AND seq>? AND type IN ({marks}) ORDER BY seq LIMIT 1",
                          (correlation_id, after_seq, *types))
        return _env(row) if row else None

    def log(self, since_seq: int = 0) -> list[Envelope]:
        return [_env(r) for r in self.db.all("SELECT * FROM events WHERE seq>? ORDER BY seq", (since_seq,))]

    def chain_done(self, correlation_id: str) -> bool:
        return self.db.one(
            "SELECT COUNT(*) n FROM deliveries d JOIN events e USING(event_id) WHERE e.correlation_id=? AND d.status IN ('PENDING','RUNNING')",
            (correlation_id,))["n"] == 0


def _env(row: dict) -> Envelope:
    return Envelope(event_id=row["event_id"], kind=row["kind"], type=row["type"], source=row["source"],
                    subject=row["subject"], payload=json.loads(row["payload"]), occurred_at=row["occurred_at"],
                    correlation_id=row["correlation_id"], causation_id=row["causation_id"], seq=row["seq"])
