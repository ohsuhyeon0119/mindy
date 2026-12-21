"""바깥과의 경계. 안쪽(core, agents)은 이 형식만 안다. 구현은 mindy/adapters 에 있다."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class RawMessage:
    source: str            # 어느 메신저에서 왔는가
    room: str              # 방 이름 또는 상대 표시 이름
    sender: str            # self | other
    ts: datetime
    text: str
    external_id: str | None = None
    kind: str = "message"  # message | call(통화 기록) | story(상대가 올린 스토리)
    meta: dict[str, Any] = field(default_factory=dict)   # call: {minutes, missed} / story: {image, alt, story_id}


class MessageSource(Protocol):
    name: str
    def poll(self) -> list[RawMessage]: ...


@dataclass(frozen=True)
class Item:
    source: str
    id: str
    title: str
    url: str
    published_at: str | None
    snippet: str
    body: str = ""
    official: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        import hashlib
        return f"{self.source}:{self.id}:{hashlib.sha1((self.title + self.body).encode()).hexdigest()[:8]}"


class InfoSource(Protocol):
    name: str
    kind: str              # listing | search
    description: str
    def search(self, query: str, now: datetime) -> list[Item]: ...
    def fetch(self, item_id: str, now: datetime) -> Item | None: ...


class Calendar(Protocol):
    def events(self, start: datetime, end: datetime) -> list[dict]: ...
    def add(self, *, title: str, start: datetime, end: datetime, note: str) -> str: ...


class Booking(Protocol):
    def describe(self, listing_id: str) -> dict | None: ...
    def hold(self, listing_id: str, option: str, quantity: int) -> dict: ...
    def get_hold(self, hold_id: str) -> dict | None: ...
    def confirm(self, hold_id: str) -> dict: ...


class Notifier(Protocol):
    def send(self, notification: dict[str, Any]) -> None: ...
