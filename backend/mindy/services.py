"""부품을 한데 묶는다. 설정과 시계를 받아 저장소·버스·어댑터를 조립한다."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mindy.adapters.registry import build_all
from mindy.adapters.vision import StoryReader
from mindy.config import Config
from mindy.core.bus import Bus
from mindy.core.clock import Clock
from mindy.core.collector import Collector
from mindy.core.db import Database
from mindy.core.inbox import Inbox
from mindy.core.notifier import NotificationPolicy
from mindy.core.scheduler import Scheduler
from mindy.privacy.pseudonym import Pseudonymizer
from mindy.stores.messages import MessageStore
from mindy.stores.people import PeopleStore, PreferenceStore
from mindy.stores.proposals import ProposalStore
from mindy.stores.watches import CheckStore, WatchStore
from mindy.stores.wiki import Wiki


@dataclass
class Services:
    cfg: Config
    clock: Clock
    db: Database
    bus: Bus
    people: PeopleStore
    prefs: PreferenceStore
    messages: MessageStore
    proposals: ProposalStore
    watches: WatchStore
    checks: CheckStore
    wiki: Wiki
    privacy: Pseudonymizer
    collector: Collector
    notifications: NotificationPolicy
    scheduler: Scheduler
    inbox: Inbox
    world: Any
    sources: dict
    calendar: Any
    booking: Any
    notifier: Any


def build_services(cfg: Config, clock: Clock) -> Services:
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.render_skills()
    db = Database(cfg.data_dir / "mindy.db")
    bus = Bus(cfg, db, clock)
    people, prefs, messages = PeopleStore(db), PreferenceStore(db, clock), MessageStore(db)
    proposals = ProposalStore(db, bus, clock)
    watches, checks = WatchStore(cfg, db, clock), CheckStore(db, clock)
    wiki = Wiki(cfg.data_dir / "memory", cfg.text("prompts/wiki_index_header.md"))
    privacy = Pseudonymizer(cfg, people, prefs)
    ad = build_all(cfg, db)
    collector = Collector(cfg, bus, clock, messages, privacy, ad["message_sources"], StoryReader(cfg, db) if cfg.stories.vision else None)
    notifications = NotificationPolicy(cfg, db, bus, clock, proposals, messages, privacy, ad["notifier"])
    scheduler = Scheduler(cfg, db, bus, clock, collector, watches, checks, people, messages, notifications, ad["sources"])
    inbox = Inbox(db, bus, clock, people, prefs, proposals, ad["message_sources"])

    # 구독 조건. config/agents.toml 의 when 값이 여기의 이름이다.
    bus.register_filter("subject_has_open_proposal", lambda e: bool(e.subject) and proposals.has_open(e.subject))
    bus.register_filter("decision_is_reject", lambda e: e.payload.get("decision") == "reject")
    bus.register_filter("decision_is_approval", lambda e: e.payload.get("decision") in ("approve", "deny"))

    return Services(cfg=cfg, clock=clock, db=db, bus=bus, people=people, prefs=prefs, messages=messages,
                    proposals=proposals, watches=watches, checks=checks, wiki=wiki, privacy=privacy,
                    collector=collector, notifications=notifications, scheduler=scheduler, inbox=inbox,
                    world=ad["world"], sources=ad["sources"], calendar=ad["calendar"], booking=ad["booking"],
                    notifier=ad["notifier"])
