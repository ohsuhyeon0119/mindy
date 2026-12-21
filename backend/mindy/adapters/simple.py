"""작은 어댑터들: 메시지 통로, 알림 기록."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from mindy.ports import RawMessage


class QueueMessageSource:
    """밖에서 밀어 넣는 통로. 검증 도구, 데모 메신저의 웹훅, 내보내기 파일 가져오기가 여기에 넣는다."""
    name = "queue"

    def __init__(self) -> None:
        self._items: list[RawMessage] = []
        self._lock = threading.Lock()

    def push(self, msg: RawMessage) -> None:
        with self._lock:
            self._items.append(msg)

    def poll(self) -> list[RawMessage]:
        with self._lock:
            out, self._items = self._items, []
        return out


class LogNotifier:
    """알림을 파일에 남긴다. 시뮬레이터 주입 같은 실제 통로는 같은 send 를 구현하면 된다."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.sent: list[dict[str, Any]] = []

    def send(self, notification: dict[str, Any]) -> None:
        self.sent.append(notification)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(notification, ensure_ascii=False) + "\n")


class StoryFeed:
    """상대가 올린 스토리. 사용자가 끝까지 본 것만 내보낸다. 보지 않은 스토리는 수집기에 닿지 않는다."""
    name = "stories"

    def __init__(self) -> None:
        self._posts: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def push(self, msg: RawMessage) -> None:
        """meta.seen 이 참이면 이미 본 스토리다. 아니면 mark_seen 이 불릴 때까지 쥐고 있는다."""
        with self._lock:
            self._posts.append({"raw": msg, "seen": bool(msg.meta.get("seen")), "sent": False})

    def mark_seen(self, room: str) -> int:
        with self._lock:
            hit = [p for p in self._posts if p["raw"].room == room and not p["seen"]]
            for p in hit:
                p["seen"] = True
        return len(hit)

    def poll(self) -> list[RawMessage]:
        with self._lock:
            out = [p for p in self._posts if p["seen"] and not p["sent"]]
            for p in out:
                p["sent"] = True
        return [p["raw"] for p in out]

    def posts(self) -> list[dict[str, Any]]:
        with self._lock:
            return [{"raw": p["raw"], "seen": p["seen"]} for p in self._posts]
