"""수집기. 메시지 소스에서 가져와 가명 처리 후 저장하고, 대화가 잠잠해지면 한 묶음으로 닫아 이벤트를 낸다."""
from __future__ import annotations

from datetime import datetime, timedelta

from mindy.config import Config
from mindy.core.bus import Bus
from mindy.core.clock import Clock
from mindy.core.events import Envelope
from mindy.ports import MessageSource, RawMessage
from mindy.privacy.pseudonym import Pseudonymizer
from mindy.stores.messages import MessageStore


class Collector:
    def __init__(self, cfg: Config, bus: Bus, clock: Clock, messages: MessageStore, privacy: Pseudonymizer,
                 sources: dict[str, MessageSource], vision=None) -> None:
        self.cfg, self.bus, self.clock, self.vision = cfg, bus, clock, vision
        self.messages, self.privacy, self.sources = messages, privacy, sources

    def poll(self) -> int:
        n = 0
        for src in self.sources.values():
            for raw in src.poll():
                n += bool(self.ingest(raw))
        return n

    def ingest(self, raw: RawMessage) -> str | None:
        person_id = self.privacy.resolve_room(raw.room)
        if person_id is None:
            return None                       # 살피기로 고르지 않은 방은 저장하지 않는다
        # Screen-derived DM timestamps can be observation times, not message times.
        old = bool(raw.meta.get("time_uncertain")) or self.clock.now() - raw.ts > timedelta(hours=self.cfg.collector.backfill_tag_older_than_hours)
        text = self.privacy.encode(raw.text)
        meta = {k: raw.meta[k] for k in ("time_precision", "source_time_label") if k in raw.meta}
        if "source_time_label" in meta:
            meta["source_time_label"] = self.privacy.encode(str(meta["source_time_label"]))
        if raw.kind == "call":                # 통화는 내용이 없다. 누가 걸었고 얼마나 이어졌는지만 남긴다
            m = raw.meta
            who = "사용자가 건 전화" if raw.sender == "self" else f"{person_id} 에게서 온 전화"
            how = (f"{m.get('minutes', 0)}분 통화" if not m.get("missed") and m.get("minutes")
                   else ("연결되지 않음" if raw.sender == "self" else "받지 못함(부재중)"))
            text = f"{who} · {how}"
            meta.update({"minutes": m.get("minutes", 0), "missed": bool(m.get("missed"))})
        elif raw.kind == "story":             # 사진은 글로 옮겨 저장한다. 원본 사진은 출처로 보일 때만 쓴다
            seen = self.vision(raw.meta.get("image")) if self.vision else None
            desc = self.privacy.encode(seen or raw.meta.get("alt") or "")
            text = " / ".join(x for x in (f"사진: {desc}" if desc else "", f"적힌 글: {text}" if text else "") if x)
            meta.update({"image": raw.meta.get("image") or "", "read_by": "vision" if seen else "alt"})
        return self.messages.add(source=raw.source, person_id=person_id, sender=raw.sender, ts=raw.ts,
                                 text=text, msg_id=raw.external_id, backfill=old, kind=raw.kind, meta=meta)

    def close_batches(self, *, force: bool = False) -> list[Envelope]:
        c, now, out = self.cfg.collector, self.clock.now(), []
        for person_id, rows in self.messages.unbatched().items():
            quiet = now - datetime.fromisoformat(rows[-1]["ts"]) >= timedelta(seconds=c.batch_quiet_seconds)
            if not (force or quiet or len(rows) >= c.batch_max_messages):
                continue
            for i in range(0, len(rows), c.batch_max_messages):
                chunk = rows[i:i + c.batch_max_messages]
                batch_id = self.messages.assign_batch([r["msg_id"] for r in chunk])
                env = self.bus.publish("MessagesReceived", source="collector", subject=person_id, payload={
                    "batch_id": batch_id, "person_id": person_id, "count": len(chunk),
                    "first_ts": chunk[0]["ts"], "last_ts": chunk[-1]["ts"],
                    "backfill": all(r["backfill"] for r in chunk)})
                out.append(env)
        return out
