"""런타임. 구독자마다 자기 몫의 전달을 가져가 처리한다. 누가 언제 도는지는 여기서, 무엇을 하는지는 처리기에서."""
from __future__ import annotations

import asyncio
import logging
import traceback
from typing import Awaitable, Callable

from mindy.core.bus import Bus, Delivery

log = logging.getLogger("mindy.runtime")
Handler = Callable[[Delivery], Awaitable[None]]


class Runtime:
    def __init__(self, bus: Bus, poll_seconds: float = 0.5) -> None:
        self.bus, self.poll_seconds = bus, poll_seconds
        self._handlers: dict[str, Handler] = {}
        self._limits: dict[str, int] = {}
        self._running: dict[str, int] = {}
        self.errors: list[tuple[str, str, str]] = []
        self.on_done: Callable[[Delivery, str | None], None] | None = None

    def register(self, consumer: str, handler: Handler, concurrency: int = 1) -> None:
        self._handlers[consumer], self._limits[consumer], self._running[consumer] = handler, concurrency, 0

    async def _run(self, d: Delivery) -> None:
        err = None
        try:
            await self._handlers[d.consumer](d)
            self.bus.ack(d)
        except asyncio.CancelledError:
            err = "런타임 종료로 처리가 중단되었습니다."
            self.bus.fail(d, err)
            raise
        except Exception as e:            # noqa: BLE001  실패는 전달 단위로 격리하고 재시도에 맡긴다
            err = f"{type(e).__name__}: {e}"
            self.errors.append((d.consumer, d.event.type, traceback.format_exc()))
            log.error("%s 가 %s 처리에 실패: %s", d.consumer, d.event.type, err)
            self.bus.fail(d, err)
        finally:
            self._running[d.consumer] -= 1
            if self.on_done:
                self.on_done(d, err)

    def _launch(self, tasks: set[asyncio.Task]) -> None:
        for consumer, limit in self._limits.items():
            while self._running[consumer] < limit:
                d = self.bus.claim(consumer)
                if d is None:
                    break
                self._running[consumer] += 1
                tasks.add(asyncio.create_task(self._run(d)))

    async def drain(self) -> None:
        """지금 처리할 수 있는 전달이 없어질 때까지 돈다. 처리 중에 생긴 이벤트도 이어서 처리한다."""
        tasks: set[asyncio.Task] = set()
        while True:
            self._launch(tasks)
            if not tasks:
                return
            # 실행 중인 에이전트가 낸 이벤트(위임 명령 등)를 기다리지 않고 바로 다른 에이전트에게 넘긴다
            _, tasks = await asyncio.wait(tasks, timeout=self.poll_seconds, return_when=asyncio.FIRST_COMPLETED)

    async def run_forever(self, tick: Callable[[], None], tick_seconds: float) -> None:
        tasks: set[asyncio.Task] = set()
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        try:
            while True:
                if loop.time() >= next_tick:
                    tick()
                    next_tick = loop.time() + tick_seconds
                self._launch(tasks)
                if tasks:
                    _, tasks = await asyncio.wait(tasks, timeout=self.poll_seconds, return_when=asyncio.FIRST_COMPLETED)
                else:
                    await asyncio.sleep(self.poll_seconds)
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
