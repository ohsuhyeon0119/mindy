"""설정에서 Deep Agent 를 조립한다. 지침·기억·절차·도구·권한이 각각 어디서 오는지가 여기서 정해진다."""
from __future__ import annotations

from typing import Any

from deepagents import FilesystemPermission, create_deep_agent
from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend

from mindy.agents.middleware import build_middleware
from mindy.agents.schemas import RESPONSES
from mindy.agents.tools import build_tools
from mindy.config import AgentSpec
from mindy.core.events import RunContext
from mindy.services import Services


def _system_prompt(S: Services, prompt_path: str, user_facing: bool = False) -> str:
    # 헌장(불변 원칙)이 맨 앞, 역할 지침이 그 뒤. 둘 다 파일이라 코드 수정 없이 고친다.
    parts = [S.cfg.charter, prompt_path] + ([S.cfg.voice] if user_facing else [])
    return "\n\n---\n\n".join(S.cfg.text(p).rstrip() for p in parts)


def _backend(S: Services, spec: AgentSpec):
    routes: dict[str, Any] = {"/skills/": FilesystemBackend(root_dir=S.cfg.data_dir / "skills", virtual_mode=True)}
    if spec.wiki != "none":
        routes["/memory/"] = FilesystemBackend(root_dir=S.wiki.root, virtual_mode=True)
    return CompositeBackend(default=StateBackend(), routes=routes)      # 그 밖의 경로는 실행 한 번짜리 작업 공간


def _permissions(spec: AgentSpec) -> list[FilesystemPermission]:
    rules = [FilesystemPermission(operations=["write"], paths=["/skills/**"], mode="deny")]
    if spec.wiki == "write":      # 색인은 코드가 만든다
        rules.append(FilesystemPermission(operations=["write"], paths=["/memory/AGENTS.md"], mode="deny"))
    elif spec.wiki == "read":
        rules.append(FilesystemPermission(operations=["write"], paths=["/memory/**"], mode="deny"))
    else:
        rules.append(FilesystemPermission(operations=["read", "write"], paths=["/memory/**"], mode="deny"))
    return rules


def build_agent(name: str, S: Services, checkpointer=None):
    spec = S.cfg.agents[name]
    limits = spec.limits or S.cfg.limits
    subagents = []
    for sub_name in spec.subagents:
        sub = S.cfg.subagents[sub_name]
        subagents.append({
            "name": sub.name,
            "description": sub.description,
            "system_prompt": _system_prompt(S, sub.prompt),
            "tools": build_tools(sub.tools, S),
            "model": sub.model or spec.model or S.cfg.models.default,
            "middleware": build_middleware(S, f"{name}/{sub.name}", limits),
            # 서브에이전트가 interrupt_on 을 주면 상위 설정을 덮어쓴다. 외부에 영향을 주는 도구만 멈춘다
            "interrupt_on": {t: {"allowed_decisions": ["approve", "reject"]} for t in sub.interrupt_on},
        })
    return create_deep_agent(
        name=name,
        model=spec.model or S.cfg.models.default,
        system_prompt=_system_prompt(S, spec.prompt, spec.user_facing),
        tools=build_tools(spec.tools, S),
        subagents=subagents or None,
        backend=_backend(S, spec),
        memory=spec.memory if spec.wiki != "none" else None,
        skills=spec.skills or None,
        permissions=_permissions(spec),
        middleware=build_middleware(S, name, limits),
        response_format=RESPONSES[spec.response] if spec.response else None,
        context_schema=RunContext,
        checkpointer=checkpointer if spec.checkpoint else None,
    )
