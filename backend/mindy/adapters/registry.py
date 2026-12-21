"""어댑터 이름 → 생성 함수. config/adapters.toml 의 값이 여기의 키다."""
from __future__ import annotations

from mindy.adapters.simple import LogNotifier, QueueMessageSource, StoryFeed
from mindy.adapters.external_messages import InstagramFileSource, KakaoFileSource
from mindy.adapters.browser import BrowserSource
from mindy.adapters.unavailable import UnavailableBooking, UnavailableCalendar
from mindy.adapters.simulator_notifications import SimulatorNotifier
from mindy.adapters.world import World, WorldBooking, WorldCalendar, WorldSource
from mindy.config import Config, SourceSpec

SOURCE_ADAPTERS = {
    "world_listing": lambda spec, world: WorldSource(spec, world),
    "world_search": lambda spec, world: WorldSource(spec, world),
    "browser": lambda spec, world: BrowserSource(spec),
}
NOTIFIERS = {
    "log": lambda cfg: LogNotifier(cfg.data_dir / "outbox.jsonl"),
    "simulator": lambda cfg: SimulatorNotifier(
        cfg.data_dir / "outbox.jsonl", generic=cfg.notification.lockscreen_generic
    ),
}
CALENDARS = {"world": lambda world: WorldCalendar(world), "unavailable": lambda world: UnavailableCalendar()}
BOOKINGS = {"world": lambda world: WorldBooking(world), "unavailable": lambda world: UnavailableBooking()}
MESSAGE_SOURCES = {"queue": lambda: QueueMessageSource(), "stories": lambda: StoryFeed()}


def build_source(spec: SourceSpec, world: World, base_url: str = ""):
    spec = spec.model_copy(update={"url_template": spec.url_template.replace("{base}", base_url)})
    return SOURCE_ADAPTERS[spec.adapter](spec, world)


def build_all(cfg: Config, db=None) -> dict:
    world = World(cfg.data_dir / "world.json")
    sources = {}
    for name in cfg.adapters.message_sources:
        if name in MESSAGE_SOURCES:
            sources[name] = MESSAGE_SOURCES[name]()
        elif name == "kakao":
            sources[name] = KakaoFileSource(cfg.external_inputs.kakao, db, cfg.runtime.timezone)
        elif name == "instagram":
            sources[name] = InstagramFileSource(cfg.external_inputs.instagram, db, cfg.runtime.timezone)
        else:
            raise ValueError(f"Unknown message source: {name}")
    return {
        "world": world,
        "sources": {name: build_source(spec, world, cfg.web.base_url) for name, spec in cfg.sources.items()},
        "notifier": NOTIFIERS[cfg.adapters.notifier](cfg),
        "calendar": CALENDARS[cfg.adapters.calendar](world),
        "booking": BOOKINGS[cfg.adapters.booking](world),
        "message_sources": sources,
    }
