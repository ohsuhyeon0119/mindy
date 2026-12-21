"""Deep Agents 미들웨어. 모든 에이전트와 서브에이전트에 같은 묶음을 건다."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from langchain.agents.middleware import (
    AgentMiddleware, ModelCallLimitMiddleware, ModelRetryMiddleware, ToolCallLimitMiddleware,
)
from langchain_core.messages import ToolMessage

from mindy.config import LimitsCfg
from mindy.core.clock import iso
from mindy.core.events import RunContext
from mindy.services import Services

_WEEKDAYS = "월화수목금토일"


class RunContextMiddleware(AgentMiddleware):
    """모델을 부를 때마다 시스템 프롬프트 끝에 지금 시각과 처리 중인 일을 붙인다.

    에이전트는 자기 시계가 없다. 검증에서는 가상 시계의 값이 여기로 들어온다.
    세션은 오래 이어지고 그 사이에 제안이 고쳐지므로, 세션의 제안이 지금 몇 번째 버전인지도 매번 붙인다.
    """

    def __init__(self, S: Services) -> None:
        super().__init__()
        self.S = S

    def _with_context(self, request):
        ctx: RunContext | None = request.runtime.context
        if ctx is None:
            return request
        now = datetime.fromisoformat(ctx.now)
        days = ", ".join(f"{d.month}/{d.day} {_WEEKDAYS[d.weekday()]}" for d in (now + timedelta(days=i) for i in range(1, 11)))
        block = (f"\n\n<지금>\n현재 시각: {ctx.now} ({_WEEKDAYS[now.weekday()]}요일)\n"
                 f"앞으로의 날짜와 요일: {days} (요일은 계산하지 말고 여기서 읽는다)\n"
                 f"처리 중인 일: {ctx.event_type}" + (f" · 대상 {ctx.subject}" if ctx.subject else "") + "\n</지금>")
        p = self.S.proposals.get(ctx.session_id) if ctx.session_id else None
        if p:
            block = block.replace("\n</지금>", f"\n이 세션의 제안: {p['proposal_id']} · 지금 버전 {p['version']} · 상태 {p['status']}"
                                  " (앞서 읽은 내용과 버전이 다르면 다시 읽는다)\n</지금>")
        return request.override(system_prompt=(request.system_prompt or "") + block)

    def wrap_model_call(self, request, handler):
        return handler(self._with_context(request))

    async def awrap_model_call(self, request, handler):
        return await handler(self._with_context(request))


STREAM: dict[str, str] = {}      # 세션 → 지금 쓰이고 있는 답의 앞부분. 화면에 글이 써지는 모습을 보이는 데만 쓴다
PROGRESS: dict[str, list[dict]] = {}      # 세션 → 이번 답을 만들며 거친 단계. 화면의 진행 표시에만 쓴다


def _step(S: Services, request) -> dict | None:
    ctx: RunContext | None = request.runtime.context
    if ctx is None or not ctx.session_id:
        return None
    call = request.tool_call
    name = call["name"]
    if name == "task":
        name = f"task:{call.get('args', {}).get('subagent_type', '')}"
    label = S.cfg.chat.progress.get(name)
    if not label:
        return None
    steps = PROGRESS.setdefault(ctx.session_id, [])
    if steps and steps[-1]["label"] == label:
        steps[-1]["done"] = False
        return steps[-1]
    steps.append({"label": label, "done": False})
    return steps[-1]


class AuditMiddleware(AgentMiddleware):
    """도구 호출을 전부 기록한다. 어떤 이벤트에서 어떤 도구가 어떤 인자로 불렸고 어떻게 끝났는지."""

    def __init__(self, S: Services, role: str) -> None:
        super().__init__()
        self.S, self.role = S, role

    def _log(self, request, result: Any, error: str | None) -> None:
        ctx: RunContext | None = request.runtime.context
        call = request.tool_call
        status = "error" if error or (isinstance(result, ToolMessage) and result.status == "error") else "ok"
        text = error or (str(result.content) if isinstance(result, ToolMessage) else type(result).__name__)
        self.S.db.run(
            "INSERT INTO audit(run_id,agent,event_id,tool,args,status,result,at) VALUES(?,?,?,?,?,?,?,?)",
            (ctx.run_id if ctx else None, self.role, ctx.event_id if ctx else None, call["name"],
             json.dumps(call.get("args", {}), ensure_ascii=False, default=str)[:4000], status, text[:2000],
             iso(self.S.clock.now())))

    def wrap_tool_call(self, request, handler):
        step = _step(self.S, request)
        try:
            result = handler(request)
        except BaseException as e:      # 승인 인터럽트도 여기로 지나간다. 기록만 하고 그대로 올린다
            self._log(request, None, type(e).__name__)
            raise
        finally:
            if step:
                step["done"] = True
        self._log(request, result, None)
        return result

    async def awrap_tool_call(self, request, handler):
        step = _step(self.S, request)
        try:
            result = await handler(request)
        except BaseException as e:
            self._log(request, None, type(e).__name__)
            raise
        finally:
            if step:
                step["done"] = True
        self._log(request, result, None)
        return result


def build_middleware(S: Services, role: str, limits: LimitsCfg) -> list[AgentMiddleware]:
    return [
        RunContextMiddleware(S),
        AuditMiddleware(S, role),
        ModelRetryMiddleware(max_retries=limits.model_retries),
        ModelCallLimitMiddleware(run_limit=limits.model_calls),
        ToolCallLimitMiddleware(run_limit=limits.tool_calls),
    ]
