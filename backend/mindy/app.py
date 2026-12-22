"""조립과 실행. 설정 → 부품 → 에이전트 → 런타임."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import dotenv_values

from mindy.config import Config, load_config
from mindy.core.clock import Clock, SystemClock
from mindy.core.runtime import Runtime
from mindy.services import Services, build_services


def load_env(cfg: Config) -> None:
    """키는 backend 또는 저장소 루트의 .env 에서 읽는다. 저장소에는 넣지 않는다."""
    for env in (cfg.root / ".env", cfg.root.parent / ".env"):
        if env.exists():
            v = dotenv_values(env)
            for src, dst in (("OPEN_API_KEY", "OPENAI_API_KEY"), ("OPENAI_API_KEY", "OPENAI_API_KEY"),
                             ("LANG_API_KEY", "LANGSMITH_API_KEY"), ("LANGSMITH_API_KEY", "LANGSMITH_API_KEY"),
                             ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY")):
                if v.get(src) and not os.environ.get(dst):
                    os.environ[dst] = v[src]
    tracing = cfg.tracing.enabled and bool(os.environ.get("LANGSMITH_API_KEY"))
    os.environ["LANGSMITH_TRACING"] = "true" if tracing else "false"
    os.environ.setdefault("LANGSMITH_PROJECT", cfg.tracing.project)


class Mindy:
    def __init__(self, S: Services, runtime: Runtime) -> None:
        self.S, self.runtime = S, runtime

    async def settle(self) -> None:
        """스케줄러를 한 번 돌리고, 그로 인한 일이 다 끝날 때까지 처리한다."""
        self.S.scheduler.tick()
        await self.runtime.drain()

    async def serve(self) -> None:
        await self.runtime.run_forever(self.S.scheduler.tick, self.S.cfg.runtime.tick_seconds)


@asynccontextmanager
async def open_mindy(cfg: Config | None = None, clock: Clock | None = None):
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    from mindy.agents.consumers import consumer_class
    from mindy.agents.factory import build_agent

    cfg = cfg or load_config()
    load_env(cfg)
    S = build_services(cfg, clock or SystemClock(cfg.runtime.timezone))
    runtime, slots = Runtime(S.bus, cfg.runtime.poll_seconds), asyncio.Semaphore(cfg.runtime.llm_max_concurrency)
    async with AsyncSqliteSaver.from_conn_string(str(cfg.data_dir / "checkpoints.db")) as saver:
        for name, spec in cfg.agents.items():
            consumer = consumer_class(name)(name, build_agent(name, S, saver), S, slots)
            runtime.register(name, consumer.handle, spec.concurrency)
        runtime.register("notifier", S.notifications.handle, 1)
        try:
            yield Mindy(S, runtime)
        finally:
            for source in S.collector.sources.values():
                close = getattr(source, "close", None)
                if close:
                    close()
            S.db.close()


if __name__ == "__main__":
    if os.environ.get("MINDY_USE_LOCAL_ADAPTERS") == "1":
        raise SystemExit("실제 데이터는 python -m mindy.live serve 로 실행하세요.")
    async def _main():
        async with open_mindy() as m:
            await m.serve()
    asyncio.run(_main())
