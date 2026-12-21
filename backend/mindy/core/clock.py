"""시계. 스케줄러와 에이전트는 이 시계만 본다. 검증에서는 VirtualClock 으로 바꿔 끼운다."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def __init__(self, tz: str) -> None:
        self._tz = ZoneInfo(tz)

    def now(self) -> datetime:
        return datetime.now(self._tz)


class VirtualClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, when: datetime) -> None:
        if when < self._now:
            raise ValueError(f"시계를 뒤로 돌릴 수 없습니다: {when} < {self._now}")
        self._now = when

    def advance(self, **delta) -> None:
        self._now += timedelta(**delta)


def parse_dt(value: str, tz: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=ZoneInfo(tz))


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")
