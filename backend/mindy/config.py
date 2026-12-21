"""설정 로더. config/*.toml 을 읽어 타입이 있는 객체로 만든다."""
from __future__ import annotations

import tomllib
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RuntimeCfg(_Strict):
    data_dir: str
    timezone: str
    llm_max_concurrency: int
    lease_seconds: int
    max_attempts: int
    retry_backoff_seconds: list[int]
    tick_seconds: int
    poll_seconds: float


class TracingCfg(_Strict):
    enabled: bool
    project: str


class ModelsCfg(_Strict):
    default: str
    vision: str


class WebCfg(_Strict):
    base_url: str


class StoriesCfg(_Strict):
    vision: bool
    assets_dir: str


class PrivacyCfg(_Strict):
    mode: Literal["names", "off"]
    mask_patterns: list[str]


class CollectorCfg(_Strict):
    batch_quiet_seconds: int
    batch_max_messages: int
    backfill_tag_older_than_hours: int


class WatchCfg(_Strict):
    default_interval_hours: float
    min_interval_hours: float
    max_active: int
    backoff_after_empty_runs: int
    backoff_multiplier: float
    max_interval_hours: float


class CheckCfg(_Strict):
    interest_sweep_every_days: int
    interest_sweep_hour: int


class SilenceCfg(_Strict):
    sweep_hour: int
    default_cadence_days: int


class NotificationCfg(_Strict):
    daily_cap: int
    quiet_hours: list[str]
    settle_seconds: int
    stage_rank: list[str]
    lockscreen_generic: bool
    lockscreen: dict[str, str]
    result_title: str
    result_body: str


class ChatCfg(_Strict):
    command_wait_seconds: int
    history_limit: int
    progress: dict[str, str] = Field(default_factory=dict)


class VoiceCfg(_Strict):
    title: int
    summary: int
    plan_step: int
    plan_steps: int
    rationale: int
    change: int
    chat_reply: int
    user_fallback: str


class LimitsCfg(_Strict):
    model_calls: int
    tool_calls: int
    model_retries: int
    claim_retries: int


class Subscription(_Strict):
    event: str
    when: str | None = None


class AgentSpec(_Strict):
    name: str = ""
    prompt: str
    user_facing: bool = False      # 사용자가 읽는 글을 쓰는가. 참이면 말투 지침이 붙고 글 검사를 받는다
    model: str | None = None
    memory: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    tools: list[str]
    subagents: list[str] = Field(default_factory=list)
    wiki: Literal["write", "read", "none"]
    response: str | None = None
    thread: Literal["per_event", "per_session"]
    order_key: Literal["global", "subject", "session"]
    concurrency: int
    checkpoint: bool = False
    limits: LimitsCfg | None = None
    subscribes: list[Subscription]


class SubagentSpec(_Strict):
    name: str = ""
    description: str
    prompt: str
    model: str | None = None
    tools: list[str]
    interrupt_on: list[str] = Field(default_factory=list)


class HandlerSpec(_Strict):
    name: str = ""
    subscribes: list[Subscription]


class AdaptersCfg(_Strict):
    notifier: str
    calendar: str
    booking: str
    message_sources: list[str]


class KakaoInputCfg(_Strict):
    directory: str = ""
    rooms: dict[str, str] = Field(default_factory=dict)
    self_senders: list[str] = Field(default_factory=lambda: ["(나)", "나"])
    refresh_command: str = ""
    refresh_interval_seconds: int = 120
    refresh_timeout_seconds: int = 60


class InstagramInputCfg(_Strict):
    directory: str = ""
    dm_threads: dict[str, str] = Field(default_factory=dict)
    story_users: dict[str, str] = Field(default_factory=dict)


class ExternalInputsCfg(_Strict):
    kakao: KakaoInputCfg = Field(default_factory=KakaoInputCfg)
    instagram: InstagramInputCfg = Field(default_factory=InstagramInputCfg)


class LivePersonCfg(_Strict):
    display_name: str
    relation: str = ""
    aliases: list[str] = Field(default_factory=list)
    birthday: str | None = None
    cadence_days: int | None = None


class SourceSpec(_Strict):
    name: str = ""
    adapter: str
    kind: Literal["listing", "search"]
    collection: str
    description: str
    label: str = ""              # 사용자에게 출처로 보일 이름
    url_template: str = ""       # 항목에 주소가 없을 때 쓰는 틀. {id} 가 항목 ID 로 바뀐다
    search_url: str = ""         # browser: {query} is percent-encoded
    search_input_selector: str = ""
    search_submit_selector: str = ""
    allowed_origins: list[str] = Field(default_factory=list)
    result_selector: str = "a[href]"
    max_results: int = 8
    timeout_ms: int = 15000
    browser_executable: str = ""


class Config(_Strict):
    root: Path
    runtime: RuntimeCfg
    tracing: TracingCfg
    models: ModelsCfg
    web: WebCfg
    stories: StoriesCfg
    privacy: PrivacyCfg
    collector: CollectorCfg
    watch: WatchCfg
    check: CheckCfg
    silence: SilenceCfg
    notification: NotificationCfg
    chat: ChatCfg
    voice_limits: VoiceCfg
    limits: LimitsCfg
    hints: dict[str, int | float | str]
    charter: str
    voice: str
    agents: dict[str, AgentSpec]
    subagents: dict[str, SubagentSpec]
    handlers: dict[str, HandlerSpec]
    adapters: AdaptersCfg
    external_inputs: ExternalInputsCfg = Field(default_factory=ExternalInputsCfg)
    live_people: dict[str, LivePersonCfg] = Field(default_factory=dict)
    sources: dict[str, SourceSpec]

    @property
    def data_dir(self) -> Path:
        p = Path(self.runtime.data_dir)
        return p if p.is_absolute() else self.root / p

    def path(self, rel: str) -> Path:
        return self.root / rel

    def text(self, rel: str) -> str:
        """지침 파일을 읽는다. {{섹션.키}} 는 설정 값으로 바뀐다. 숫자를 지침에 직접 적지 않기 위해서다."""
        import re

        def sub(m: "re.Match[str]") -> str:
            node: object = self
            for part in m.group(1).split("."):
                node = node[part] if isinstance(node, dict) else getattr(node, part)
            return str(node)
        return re.sub(r"\{\{\s*([\w.]+)\s*\}\}", sub, self.path(rel).read_text(encoding="utf-8"))

    def render_skills(self) -> Path:
        """skills/ 를 설정 값을 채워 data_dir/skills 로 옮긴다. 에이전트는 채워진 쪽을 읽는다."""
        import shutil
        out = self.data_dir / "skills"
        shutil.rmtree(out, ignore_errors=True)
        for src in (self.root / "skills").rglob("*"):
            if src.is_file():
                dst = out / src.relative_to(self.root / "skills")
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(self.text(str(src.relative_to(self.root))), encoding="utf-8")
        return out

    def subscriptions(self) -> list[tuple[str, Subscription]]:
        out = []
        for group in (self.agents, self.handlers):
            for name, spec in group.items():
                out += [(name, s) for s in spec.subscribes]
        return out


def apply_overrides(cfg: "Config", overrides: dict[str, object]) -> None:
    """점으로 이은 키로 값을 덮어쓴다. 예: {"notification.daily_cap": 5}. 검증 시나리오가 쓴다."""
    for dotted, value in overrides.items():
        *path, leaf = dotted.split(".")
        node: object = cfg
        for part in path:
            node = node[part] if isinstance(node, dict) else getattr(node, part)
        if isinstance(node, dict):
            node[leaf] = value
        else:
            setattr(node, leaf, value)


def require_mock_adapters(cfg: "Config") -> None:
    """Fail closed if a replay configuration tries to use a real adapter."""
    invalid = (set(cfg.adapters.message_sources) - {"queue", "stories"}
               or cfg.adapters.booking != "world" or cfg.adapters.calendar != "world"
               or cfg.adapters.notifier not in {"log", "simulator"}
               or any(s.adapter not in {"world_listing", "world_search"} for s in cfg.sources.values()))
    if invalid:
        raise ValueError("Mock replays require mock message, web, booking and calendar adapters")


def load_config(root: str | Path | None = None, *, data_dir: str | Path | None = None,
                allow_local_adapters: bool = True, use_local_adapters: bool | None = None) -> Config:
    root = Path(root or Path(__file__).resolve().parent.parent)
    with open(root / "config" / "mindy.toml", "rb") as f:
        base = tomllib.load(f)
    with open(root / "config" / "agents.toml", "rb") as f:
        ag = tomllib.load(f)
    with open(root / "config" / "adapters.toml", "rb") as f:
        ad = tomllib.load(f)
    # Private paths and account mappings are loaded only on explicit opt-in.
    local: dict = {}
    use_local = os.environ.get("MINDY_USE_LOCAL_ADAPTERS") == "1" if use_local_adapters is None else use_local_adapters
    if allow_local_adapters and use_local:
        local_path = root / "config" / "adapters.local.toml"
        if not local_path.is_file():
            raise ValueError(f"Local adapters requested but {local_path} is missing")
        with open(local_path, "rb") as f:
            local = tomllib.load(f)
        ad["adapters"].update(local.get("adapters", {}))
        ad["sources"].update(local.get("sources", {}))
        ad["external_inputs"] = local.get("external_inputs", {})
    for group in (ag.get("agents", {}), ag.get("subagents", {}), ag.get("handlers", {}), ad.get("sources", {})):
        for name, spec in group.items():
            spec["name"] = name
    if data_dir is not None:
        base["runtime"]["data_dir"] = str(data_dir)
    base["voice_limits"] = base.pop("voice")
    return Config(root=root, **base, charter=ag["charter"], voice=ag["voice"], agents=ag["agents"],
                  subagents=ag.get("subagents", {}), handlers=ag.get("handlers", {}),
                  adapters=ad["adapters"], sources=ad.get("sources", {}),
                  external_inputs=ad.get("external_inputs", {}), live_people=local.get("people", {}))
