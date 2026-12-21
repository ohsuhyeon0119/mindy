"""Watch(외부 감시 목표)와 Check(미래 재평가 예약). 에이전트가 스스로 만드는 다음 계기다."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from mindy.config import Config
from mindy.core.clock import Clock, iso
from mindy.core.db import Database, dumps


class WatchStore:
    def __init__(self, cfg: Config, db: Database, clock: Clock) -> None:
        self.cfg, self.db, self.clock = cfg, db, clock

    def register(self, *, person_id: str | None, topic: str, objective: str, sources: list[str], queries: list[str],
                 interval_hours: float | None, proposal_id: str | None) -> tuple[dict, bool]:
        """같은 사람·주제의 활성 Watch 가 있으면 목표를 갱신한다. (watch, 새로 만들었는가)"""
        w = self.cfg.watch
        hours = min(max(interval_hours or w.default_interval_hours, w.min_interval_hours), w.max_interval_hours)
        now = self.clock.now()
        dup = self.db.one("SELECT watch_id FROM watches WHERE status='ACTIVE' AND topic=? AND person_id IS ?", (topic, person_id))
        if dup:
            self.db.run("UPDATE watches SET objective=?, sources=?, queries=?, interval_hours=?, proposal_id=COALESCE(?,proposal_id),"
                        " next_run_at=? WHERE watch_id=?",
                        (objective, dumps(sources), dumps(queries), hours, proposal_id, iso(now), dup["watch_id"]))
            return self.get(dup["watch_id"]), False
        if len(self.active()) >= w.max_active:
            raise ValueError(f"활성 Watch 가 상한({w.max_active})에 닿았습니다. 덜 중요한 것을 cancel_watch 로 정리하세요.")
        wid = f"watch_{uuid.uuid4().hex[:6]}"
        self.db.run("INSERT INTO watches(watch_id,person_id,topic,objective,sources,queries,interval_hours,next_run_at,status,proposal_id,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (wid, person_id, topic, objective, dumps(sources), dumps(queries), hours, iso(now), "ACTIVE", proposal_id, iso(now)))
        return self.get(wid), True

    def cancel(self, watch_id: str, reason: str) -> bool:
        return bool(self.db.run("UPDATE watches SET status='CLOSED', closed_reason=? WHERE watch_id=? AND status='ACTIVE'",
                                (reason, watch_id)))

    def get(self, watch_id: str) -> dict | None:
        r = self.db.one("SELECT * FROM watches WHERE watch_id=?", (watch_id,))
        if r:
            for k in ("sources", "queries", "known"):
                r[k] = json.loads(r[k])
        return r

    def active(self, person_id: str | None = None) -> list[dict]:
        rows = self.db.all("SELECT watch_id FROM watches WHERE status='ACTIVE' ORDER BY created_at")
        out = [self.get(r["watch_id"]) for r in rows]
        return [w for w in out if person_id is None or w["person_id"] == person_id]

    def due(self) -> list[dict]:
        now = iso(self.clock.now())
        return [w for w in self.active() if w["next_run_at"] <= now]

    def set_notes(self, watch_id: str, notes: str) -> None:
        self.db.run("UPDATE watches SET notes=? WHERE watch_id=?", (notes, watch_id))

    def add_known(self, watch_id: str, fingerprints: list[str]) -> None:
        w = self.get(watch_id)
        self.db.run("UPDATE watches SET known=? WHERE watch_id=?", (dumps(sorted(set(w["known"]) | set(fingerprints))), watch_id))

    def bump(self, watch_id: str) -> None:
        """조회를 맡긴 직후, 같은 Watch 가 다음 틱에 또 뜨지 않도록 다음 시각만 민다."""
        w = self.get(watch_id)
        self.db.run("UPDATE watches SET next_run_at=? WHERE watch_id=?",
                    (iso(self.clock.now() + timedelta(hours=w["interval_hours"])), watch_id))

    def mark_run(self, watch_id: str, *, found: bool) -> None:
        """다음 조회 시각을 잡는다. 소득 없는 조회가 이어지면 주기를 늘린다."""
        w, c = self.get(watch_id), self.cfg.watch
        empty = 0 if found else w["empty_runs"] + 1
        hours = w["interval_hours"]
        if empty and empty % c.backoff_after_empty_runs == 0:
            hours = min(hours * c.backoff_multiplier, c.max_interval_hours)
        now = self.clock.now()
        self.db.run("UPDATE watches SET last_run_at=?, next_run_at=?, empty_runs=?, interval_hours=? WHERE watch_id=?",
                    (iso(now), iso(now + timedelta(hours=hours)), empty, hours, watch_id))


class CheckStore:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db, self.clock = db, clock

    def schedule(self, *, person_id: str | None, topic: str | None, objective: str, due_at: datetime,
                 proposal_id: str | None) -> tuple[dict, bool]:
        dup = self.db.one("SELECT * FROM checks WHERE status='SCHEDULED' AND person_id IS ? AND topic IS ? AND substr(due_at,1,13)=?",
                          (person_id, topic, iso(due_at)[:13]))
        if dup:
            return dup, False
        cid = f"check_{uuid.uuid4().hex[:6]}"
        self.db.run("INSERT INTO checks VALUES(?,?,?,?,?,?,?,?)",
                    (cid, person_id, topic, objective, iso(due_at), proposal_id, "SCHEDULED", iso(self.clock.now())))
        return self.db.one("SELECT * FROM checks WHERE check_id=?", (cid,)), True

    def due(self) -> list[dict]:
        return self.db.all("SELECT * FROM checks WHERE status='SCHEDULED' AND due_at<=? ORDER BY due_at", (iso(self.clock.now()),))

    def mark(self, check_id: str, status: str) -> None:
        self.db.run("UPDATE checks SET status=? WHERE check_id=?", (status, check_id))

    def list(self, person_id: str | None = None, *, scheduled_only: bool = True) -> list[dict]:
        rows = self.db.all("SELECT * FROM checks ORDER BY due_at")
        return [r for r in rows if (not scheduled_only or r["status"] == "SCHEDULED")
                and (person_id is None or r["person_id"] == person_id)]
