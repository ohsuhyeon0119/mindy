"""스케줄러. 시간이 됐다는 사실만 알린다. 무엇을 할지는 받은 에이전트가 판단한다."""
from __future__ import annotations

from datetime import datetime, timedelta

from mindy.config import Config
from mindy.core.bus import Bus
from mindy.core.clock import Clock, iso
from mindy.core.collector import Collector
from mindy.core.db import Database
from mindy.core.notifier import NotificationPolicy
from mindy.ports import InfoSource
from mindy.stores.messages import MessageStore
from mindy.stores.people import PeopleStore
from mindy.stores.watches import CheckStore, WatchStore


class Scheduler:
    def __init__(self, cfg: Config, db: Database, bus: Bus, clock: Clock, collector: Collector, watches: WatchStore,
                 checks: CheckStore, people: PeopleStore, messages: MessageStore, notifications: NotificationPolicy,
                 sources: dict[str, InfoSource]) -> None:
        self.cfg, self.db, self.bus, self.clock = cfg, db, bus, clock
        self.collector, self.watches, self.checks = collector, watches, checks
        self.people, self.messages, self.notifications, self.sources = people, messages, notifications, sources

    def tick(self) -> None:
        self.collector.poll()
        self.collector.close_batches()
        self._watches()
        self._checks()
        self._silence_sweep()
        self._interest_sweep()
        self.notifications.release_due()

    def _watches(self) -> None:
        now = self.clock.now()
        for w in self.watches.due():
            if self._listing_only_and_nothing_new(w, now):
                self.watches.mark_run(w["watch_id"], found=False)   # 에이전트를 깨우지 않는다
                continue
            self.watches.bump(w["watch_id"])
            self.bus.publish("WatchDue", source="scheduler", subject=w["watch_id"],
                             payload={"watch_id": w["watch_id"], "topic": w["topic"]})

    def _listing_only_and_nothing_new(self, w: dict, now: datetime) -> bool:
        srcs = [self.sources.get(s) for s in w["sources"]]
        if not srcs or not w["queries"] or any(s is None or s.kind != "listing" for s in srcs):
            return False
        seen = {i.fingerprint for s in srcs for q in w["queries"] for i in s.search(q, now)}
        return seen <= set(w["known"])

    def _checks(self) -> None:
        for c in self.checks.due():
            self.checks.mark(c["check_id"], "FIRED")
            self.bus.publish("CheckDue", source="scheduler", subject=c["person_id"], payload={
                "check_id": c["check_id"], "person_id": c["person_id"], "topic": c["topic"],
                "objective": c["objective"], "proposal_id": c["proposal_id"], "due_at": c["due_at"]})

    def _once_per_day(self, key: str, hour: int, every_days: int = 1, *, skip_first: bool = False) -> bool:
        now = self.clock.now()
        last = self.db.kv_get(key)
        if last is None and skip_first:       # 첫 주기는 건너뛰고 기준 시각만 잡는다
            self.db.kv_set(key, iso(now))
            return False
        if now.hour < hour:
            return False
        if last and (now.date() - datetime.fromisoformat(last).date()).days < every_days:
            return False
        self.db.kv_set(key, iso(now))
        return True

    def _silence_sweep(self) -> None:
        if not self._once_per_day("silence_sweep", self.cfg.silence.sweep_hour):
            return
        now = self.clock.now()
        for p in self.people.list():
            cadence = p["cadence_days"] or self.cfg.silence.default_cadence_days
            last = self.messages.last(p["person_id"])
            if not cadence or not last:
                continue
            silent = now - datetime.fromisoformat(last["ts"])
            if silent >= timedelta(days=cadence):
                self.bus.publish("SilenceDetected", source="scheduler", subject=p["person_id"],
                                 dedupe_key=f"silence:{p['person_id']}:{last['msg_id']}",   # 조용한 기간마다 한 번
                                 payload={"person_id": p["person_id"], "last_message_at": last["ts"],
                                          "days_silent": silent.days, "cadence_days": cadence})

    def _interest_sweep(self) -> None:
        days = self.cfg.check.interest_sweep_every_days
        if days and self._once_per_day("interest_sweep", self.cfg.check.interest_sweep_hour, days, skip_first=True):
            self.bus.publish("CheckDue", source="scheduler", subject=None, payload={
                "kind": "interest_sweep",
                "objective": "Wiki 의 관심사·바람 중 아직 Watch 나 제안으로 이어지지 않은 것이 있는지 훑는다."})
