"""가명 처리된 원문 메시지. 근거의 원천이며 에이전트는 read 만 한다."""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from mindy.core.clock import iso
from mindy.core.db import Database

PREFIX = {"message": "msg", "call": "call", "story": "story"}
CONTACT = ("message", "call")      # 두 사람이 실제로 닿은 기록. 스토리는 상대가 혼자 올린 것이라 연락이 아니다


class MessageStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, *, source: str, person_id: str, sender: str, ts: datetime, text: str,
            msg_id: str | None = None, backfill: bool = False, kind: str = "message", meta: dict | None = None) -> str | None:
        msg_id = msg_id or f"{PREFIX.get(kind, 'msg')}_{uuid.uuid4().hex[:8]}"
        n = self.db.run("INSERT OR IGNORE INTO messages(msg_id,source,person_id,sender,ts,text,backfill,kind,meta) VALUES(?,?,?,?,?,?,?,?,?)",
                        (msg_id, source, person_id, sender, iso(ts), text, int(backfill), kind, json.dumps(meta or {}, ensure_ascii=False)))
        return msg_id if n else None

    def read(self, person_id: str, *, since: str | None = None, until: str | None = None, limit: int = 50) -> list[dict]:
        sql, p = "SELECT * FROM messages WHERE person_id=?", [person_id]
        if since or until:
            # Observation time cannot establish that a message was said inside a requested interval.
            sql += " AND COALESCE(json_extract(meta, '$.time_precision'), '') != 'observed'"
        if since:
            sql, p = sql + " AND ts>=?", p + [since]
        if until:
            sql, p = sql + " AND ts<=?", p + [until]
        rows = self.db.all(sql + " ORDER BY ts DESC, seq DESC LIMIT ?", (*p, limit))
        return rows[::-1]

    def batch(self, batch_id: str) -> list[dict]:
        return self.db.all("SELECT * FROM messages WHERE batch_id=? ORDER BY ts, seq", (batch_id,))

    def last(self, person_id: str) -> dict | None:
        """마지막으로 닿은 기록(메시지나 통화)."""
        return self.db.one("SELECT * FROM messages WHERE person_id=? AND kind IN ('message','call') "
                           "AND COALESCE(json_extract(meta, '$.time_precision'), '') != 'observed' "
                           "ORDER BY ts DESC, seq DESC LIMIT 1",
                           (person_id,))

    def unbatched(self) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in self.db.all("SELECT * FROM messages WHERE batch_id IS NULL ORDER BY ts, seq"):
            out.setdefault(r["person_id"], []).append(r)
        return out

    def assign_batch(self, msg_ids: list[str]) -> str:
        batch_id = f"bat_{uuid.uuid4().hex[:8]}"
        with self.db.tx() as c:
            c.executemany("UPDATE messages SET batch_id=? WHERE msg_id=?", [(batch_id, m) for m in msg_ids])
        return batch_id


def render(rows: list[dict]) -> str:
    """에이전트에게 보여 주는 형식. 메시지 ID 가 근거 참조가 된다."""
    if not rows:
        return "(해당 구간에 메시지 없음)"
    from datetime import datetime
    days = "월화수목금토일"
    def line(r: dict) -> str:
        meta = json.loads(r.get("meta") or "{}")
        when = f"{r['ts'][:10]}({days[datetime.fromisoformat(r['ts']).weekday()]}) {r['ts'][11:16]}"
        if meta.get("time_precision") == "observed":
            label = meta.get("source_time_label") or ""
            when = f"수집 시각 {when} (발화 시각 미확인" + (f", 원문 표시: {label}" if label else "") + ")"
        return f"[{r['msg_id']}] {when} {_who(r)}: {r['text']}"
    return "\n".join(line(r) for r in rows)


def _who(r: dict) -> str:
    if r.get("kind") == "call":
        return "(통화 기록)"
    if r.get("kind") == "story":
        return f"(스토리) {r['person_id']}"
    return "사용자" if r["sender"] == "self" else r["person_id"]
