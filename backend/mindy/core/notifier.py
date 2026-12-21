"""알림 정책의 집행. 에이전트는 알릴 가치를 제안할 뿐이고, 보낼지 말지는 여기서 규칙으로 정한다."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from mindy.config import Config
from mindy.core.bus import Bus
from mindy.core.clock import Clock, iso
from mindy.core.db import Database
from mindy.ports import Notifier
from mindy.privacy.pseudonym import Pseudonymizer
from mindy.stores.messages import MessageStore
from mindy.stores.proposals import CLOSED, ProposalStore


class NotificationPolicy:
    def __init__(self, cfg: Config, db: Database, bus: Bus, clock: Clock, proposals: ProposalStore,
                 messages: MessageStore, privacy: Pseudonymizer, notifier: Notifier) -> None:
        self.cfg, self.db, self.bus, self.clock = cfg, db, bus, clock
        self.proposals, self.messages, self.privacy, self.notifier = proposals, messages, privacy, notifier

    # ---- 요청 접수 (request_notification 도구가 부른다)
    def request(self, *, proposal_id: str, stage: str, urgency: str, title: str, body: str, reason: str) -> int:
        if stage not in self.cfg.notification.stage_rank:
            raise ValueError(f"stage 는 {self.cfg.notification.stage_rank} 중 하나여야 합니다.")
        with self.db.tx() as c:
            cur = c.execute(
                "INSERT INTO notifications(proposal_id,stage,urgency,title,body,reason,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (proposal_id, stage, urgency, title, body, reason, "REQUESTED", iso(self.clock.now())))
            nid = cur.lastrowid
            prop = self.proposals.get(proposal_id)
            self.bus.publish("NotificationRequested", source="proposal", subject=prop["person_id"] if prop else None,
                             payload={"notification_id": nid, "proposal_id": proposal_id, "stage": stage})
        return nid

    # ---- 버스 구독자: 요청 하나를 판정한다
    async def handle(self, delivery) -> None:
        self.decide(delivery.event.payload["notification_id"])

    def decide(self, nid: int) -> str:
        n = self.db.one("SELECT * FROM notifications WHERE id=?", (nid,))
        if n is None or n["status"] not in ("REQUESTED", "HELD"):
            return n["status"] if n else "MISSING"
        prop = self.proposals.get(n["proposal_id"])
        now = self.clock.now()
        if prop is None or (prop["status"] in CLOSED and n["stage"] != "result"):     # 끝난 일의 결과는 제안이 닫힌 뒤에도 알린다
            return self._set(nid, "SUPPRESSED", "proposal_closed")
        if prop["snoozed_until"] and prop["snoozed_until"] > iso(now):
            return self._set(nid, "SUPPRESSED", "snoozed")
        if self.db.one("SELECT 1 FROM notifications WHERE proposal_id=? AND stage=? AND status='SENT'",
                       (n["proposal_id"], n["stage"])):
            return self._set(nid, "SUPPRESSED", "duplicate_stage")
        held = self.db.one("SELECT * FROM notifications WHERE proposal_id=? AND status='HELD' AND id<>?", (n["proposal_id"], nid))
        if held:                              # 보류 중인 알림과 합친다. 더 뒤 단계와 최신 문구가 남는다
            rank = self.cfg.notification.stage_rank.index
            stage = n["stage"] if rank(n["stage"]) >= rank(held["stage"]) else held["stage"]
            self.db.run("UPDATE notifications SET stage=?, urgency=?, title=?, body=?, reason=? WHERE id=?",
                        (stage, n["urgency"], n["title"], n["body"], n["reason"], held["id"]))
            self._set(nid, "SUPPRESSED", f"merged_into:{held['id']}")
            return self.decide(held["id"])
        send_after = self._send_after(prop["person_id"], n["urgency"], now)
        if send_after > now:
            self.db.run("UPDATE notifications SET status='HELD', status_reason=?, send_after=? WHERE id=?",
                        ("waiting", iso(send_after), nid))
            return "HELD"
        return self._send(n, prop)

    def release_due(self) -> None:
        """스케줄러가 틱마다 부른다. 보류 시간이 지난 알림을 다시 판정한다."""
        for n in self.db.all("SELECT id FROM notifications WHERE status='HELD' AND send_after<=?", (iso(self.clock.now()),)):
            self.decide(n["id"])

    # ---- 규칙
    def _send_after(self, person_id: str, urgency: str, now: datetime) -> datetime:
        cfg, when = self.cfg.notification, now
        last = self.messages.last(person_id)
        if last and urgency != "high":        # 대화가 오가는 중이면 잠잠해질 때까지 기다린다
            settle = datetime.fromisoformat(last["ts"]) + timedelta(seconds=cfg.settle_seconds)
            when = max(when, settle)
        start, end = (time.fromisoformat(t) for t in cfg.quiet_hours)
        t = when.timetz().replace(tzinfo=None)
        in_quiet = (t >= start or t < end) if start > end else (start <= t < end)
        if in_quiet:
            day = when.date() + timedelta(days=1 if (start > end and t >= start) else 0)
            when = datetime.combine(day, end, tzinfo=when.tzinfo)
        return when

    def _send(self, n: dict, prop: dict) -> str:
        now, cfg = self.clock.now(), self.cfg.notification
        sent_today = self.db.one("SELECT COUNT(*) c FROM notifications WHERE status='SENT' AND substr(sent_at,1,10)=?",
                                 (iso(now)[:10],))["c"]
        if sent_today >= cfg.daily_cap:
            return self._set(n["id"], "SUPPRESSED", "daily_cap")
        title, body = self.privacy.decode(n["title"]), self.privacy.decode(n["body"])
        self.notifier.send({
            "proposal_id": n["proposal_id"], "version": prop["version"], "stage": n["stage"], "at": iso(now),
            "lockscreen": cfg.lockscreen.get(n["stage"], title) if cfg.lockscreen_generic else title,
            "title": title, "body": body})
        with self.db.tx():
            self.db.run("UPDATE notifications SET status='SENT', status_reason=NULL, sent_at=? WHERE id=?", (iso(now), n["id"]))
            self.bus.publish("NotificationSent", source="notifier", subject=prop["person_id"],
                             payload={"notification_id": n["id"], "proposal_id": n["proposal_id"], "stage": n["stage"]})
        return "SENT"

    def _set(self, nid: int, status: str, reason: str) -> str:
        self.db.run("UPDATE notifications SET status=?, status_reason=? WHERE id=?", (status, reason, nid))
        return status
