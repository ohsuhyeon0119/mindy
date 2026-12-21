"""통제된 바깥 세계. JSON 파일 하나가 예매처·웹·장소 검색·캘린더·예약 내역 역할을 한다.

실제 서비스 어댑터로 갈아 끼울 때도 ports 의 형식은 그대로다.
"""
from __future__ import annotations

import copy
import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from mindy.ports import Item

_EMPTY = {"listings": [], "web": [], "places": [], "calendar": [], "holds": [], "bookings": []}


class World:
    def __init__(self, path: Path) -> None:
        self.path, self._lock = path, threading.RLock()
        if not path.exists():
            self.save(copy.deepcopy(_EMPTY))

    def load(self) -> dict[str, Any]:
        with self._lock:
            return {**copy.deepcopy(_EMPTY), **json.loads(self.path.read_text(encoding="utf-8"))}

    def save(self, data: dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def mutate(self, fn) -> Any:
        with self._lock:
            data = self.load()
            out = fn(data)
            self.save(data)
            return out


def _at(text: str, ref: datetime) -> datetime:
    """세계 파일의 시각에 시간대가 없으면 기준 시각의 시간대로 본다."""
    t = datetime.fromisoformat(text)
    return t if t.tzinfo else t.replace(tzinfo=ref.tzinfo)


def _visible(entry: dict, now: datetime) -> bool:
    if entry.get("published") is False:
        return False
    vf = entry.get("visible_from")
    return not vf or _at(vf, now) <= now


def _item(source: str, e: dict, url_template: str = "") -> Item:
    extra = {k: v for k, v in e.items() if k in ("date", "venue", "prices", "stock", "sale_opens_at", "price", "area", "category", "near", "hours")}
    return Item(source=source, id=e["id"], title=e["title"], url=e.get("url") or url_template.replace("{id}", e["id"]), published_at=e.get("published_at"),
                snippet=e.get("snippet", e.get("body", "")[:120]), body=e.get("body", ""), official=e.get("official"), extra=extra)


class WorldSource:
    """world.json 의 한 묶음을 정보원으로 노출한다. listing 과 search 가 같은 구현을 쓴다."""

    def __init__(self, spec, world: World) -> None:
        self.name, self.kind, self.description = spec.name, spec.kind, spec.description
        self.label, self._url = spec.label or spec.name, spec.url_template
        self._world, self._collection = world, spec.collection

    def search(self, query: str, now: datetime) -> list[Item]:
        tokens = [t for t in query.lower().replace(",", " ").split() if len(t) > 1]
        scored = []
        for e in self._world.load()[self._collection]:
            if not _visible(e, now):
                continue
            hay = " ".join([e["title"], e.get("body", ""), " ".join(e.get("tags", []))]).lower()
            hay_ns = hay.replace(" ", "")
            score = sum(1 for t in tokens if t in hay or t in hay_ns)
            if score:
                scored.append((score, e))
        scored.sort(key=lambda x: -x[0])
        return [_item(self.name, e, self._url) for _, e in scored[:8]]

    def fetch(self, item_id: str, now: datetime) -> Item | None:
        for e in self._world.load()[self._collection]:
            if e["id"] == item_id and _visible(e, now):
                return _item(self.name, e, self._url)
        return None


class WorldCalendar:
    def __init__(self, world: World) -> None:
        self._world = world

    def events(self, start: datetime, end: datetime) -> list[dict]:
        return [e for e in self._world.load()["calendar"]
                if _at(e["end"], start) > start and _at(e["start"], end) < end]

    def add(self, *, title: str, start: datetime, end: datetime, note: str) -> str:
        eid = f"cal_{uuid.uuid4().hex[:6]}"
        self._world.mutate(lambda d: d["calendar"].append(
            {"id": eid, "title": title, "start": start.isoformat(), "end": end.isoformat(), "note": note, "by": "mindy"}))
        return eid


class WorldBooking:
    def __init__(self, world: World) -> None:
        self._world = world

    def describe(self, listing_id: str) -> dict | None:
        return next((e for e in self._world.load()["listings"] if e["id"] == listing_id and e.get("published", True)), None)

    def hold(self, listing_id: str, option: str, quantity: int) -> dict:
        if type(quantity) is not int or quantity < 1:
            raise ValueError("수량은 1 이상의 정수여야 합니다.")

        def fn(d):
            listing = next((e for e in d["listings"] if e["id"] == listing_id and e.get("published", True)), None)
            if listing is None:
                raise ValueError(f"공고를 찾을 수 없습니다: {listing_id}")
            if option not in listing["prices"]:
                raise ValueError(f"종류는 {list(listing['prices'])} 중 하나여야 합니다.")
            if listing.get("stock", {}).get(option, 0) < quantity:
                raise ValueError(f"{option} 남은 수량이 부족합니다.")
            hold = {"hold_id": f"hold_{uuid.uuid4().hex[:6]}", "listing_id": listing_id, "title": listing["title"],
                    "date": listing.get("date"), "option": option, "quantity": quantity,
                    "unit_price": listing["prices"][option], "total": listing["prices"][option] * quantity, "status": "HELD"}
            d["holds"].append(hold)
            return hold
        return self._world.mutate(fn)

    def get_hold(self, hold_id: str) -> dict | None:
        return next((h for h in self._world.load()["holds"] if h["hold_id"] == hold_id), None)

    def confirm(self, hold_id: str) -> dict:
        def fn(d):
            hold = next((h for h in d["holds"] if h["hold_id"] == hold_id), None)
            if hold is None:
                raise ValueError(f"선점 내역이 없습니다: {hold_id}")
            if hold["status"] == "CONFIRMED":      # 재시도해도 이중 예약이 되지 않는다
                return next(b for b in d["bookings"] if b["hold_id"] == hold_id)
            listing = next((e for e in d["listings"] if e["id"] == hold["listing_id"] and e.get("published", True)), None)
            if listing is None or hold["option"] not in listing.get("prices", {}):
                raise ValueError("예약 대상을 더 이상 찾을 수 없습니다.")
            if type(hold["quantity"]) is not int or hold["quantity"] < 1:
                raise ValueError("수량은 1 이상의 정수여야 합니다.")
            if listing.get("stock", {}).get(hold["option"], 0) < hold["quantity"]:
                raise ValueError(f"{hold['option']} 남은 수량이 부족합니다.")
            listing["stock"][hold["option"]] -= hold["quantity"]
            hold["status"] = "CONFIRMED"
            receipt = {"booking_id": f"BK-{uuid.uuid4().hex[:8].upper()}", **{k: hold[k] for k in
                       ("hold_id", "listing_id", "title", "date", "option", "quantity", "total")}}
            d["bookings"].append(receipt)
            return receipt
        return self._world.mutate(fn)
