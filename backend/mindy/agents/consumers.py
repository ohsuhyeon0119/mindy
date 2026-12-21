"""에이전트를 버스에 붙이는 구독 처리기. 전달 하나를 받아 에이전트 실행 하나로 바꾸고, 결과를 상태와 이벤트로 남긴다."""
from __future__ import annotations

import asyncio
import json
import time
import uuid
import warnings
from typing import Any

from langgraph.types import Command

from mindy.core.bus import Delivery
from mindy.core.clock import iso
from mindy.agents.middleware import PROGRESS, STREAM
from mindy.agents.tools import CITES
from mindy.agents.voice import lint, too_long
from mindy.core.events import RunContext, current_cause
from mindy.services import Services

warnings.filterwarnings("ignore", message="Pydantic serializer warnings")


def render_event(d: Delivery) -> str:
    e = d.event
    return (f"[{e.kind}] {e.type}\n발생 시각: {e.occurred_at}\n대상: {e.subject or '-'}\n"
            f"내용:\n{json.dumps(e.payload, ensure_ascii=False, indent=1)}")


class AgentConsumer:
    def __init__(self, name: str, graph, S: Services, llm_slots: asyncio.Semaphore) -> None:
        self.name, self.graph, self.S, self.spec, self._slots = name, graph, S, S.cfg.agents[name], llm_slots

    # ---- 에이전트별로 바꾸는 부분
    def thread_id(self, d: Delivery) -> str:
        return f"{self.name}:{d.event.event_id}"

    def build_input(self, d: Delivery) -> Any:
        return {"messages": [{"role": "user", "content": render_event(d)}]}

    async def before(self, d: Delivery, ctx: RunContext) -> Any:
        return None

    async def verify(self, d: Delivery, ctx: RunContext, result: dict, before: Any) -> str | None:
        """에이전트의 보고가 실제로 일어난 일과 맞는지 본다. 어긋나면 바로잡으라는 말을 돌려준다."""
        return None

    async def after(self, d: Delivery, ctx: RunContext, result: dict, before: Any) -> None:
        return None

    def _ok_tools(self, ctx: RunContext) -> set[str]:
        rows = self.S.db.all("SELECT tool, result FROM audit WHERE run_id=? AND status='ok'", (ctx.run_id,))
        return {r["tool"] for r in rows if not (r["result"] or "").startswith(("거부됨", "실패", "없는 ", "명부에 없는"))}

    streams = False      # 답이 써지는 대로 화면에 흘려보낼 에이전트만 True

    async def _run(self, inp, ctx: RunContext, config: dict) -> dict:
        """그래프를 한 번 돌린다. 흘려보내는 에이전트는 마지막 답의 글자를 STREAM 에 쌓는다. 결과는 ainvoke 와 같다."""
        sid = ctx.session_id if self.streams else None
        if not sid:
            return await self.graph.ainvoke(inp, context=ctx, config=config)
        STREAM[sid], result, interrupts = "", {}, None
        async for mode, chunk in self.graph.astream(inp, context=ctx, config=config, stream_mode=["messages", "values", "updates"]):
            if mode == "values":
                result = chunk
            elif mode == "updates":
                interrupts = chunk.get("__interrupt__") or interrupts
            else:
                msg, meta = chunk
                ns = meta.get("langgraph_checkpoint_ns", "")
                if type(msg).__name__ != "AIMessageChunk" or "|" in ns or ns.startswith("tools"):
                    continue      # 도구 결과와 서브에이전트의 글은 사용자에게 가는 답이 아니다
                if getattr(msg, "tool_call_chunks", None):
                    STREAM[sid] = ""      # 도구를 부르기 전의 혼잣말은 답이 아니다
                    continue
                text = msg.content if isinstance(msg.content, str) else "".join(
                    b.get("text", "") for b in msg.content if isinstance(b, dict))
                if text:
                    STREAM[sid] += text
        STREAM.pop(sid, None)
        if interrupts:
            result = {**result, "__interrupt__": list(interrupts)}
        return result

    # ---- 공통
    async def handle(self, d: Delivery) -> None:
        S, e = self.S, d.event
        ctx = RunContext(agent=self.name, run_id=f"run_{uuid.uuid4().hex[:8]}", event_id=e.event_id, event_type=e.type,
                         correlation_id=e.correlation_id, subject=e.subject, now=iso(S.clock.now()),
                         session_id=e.payload.get("session_id"))
        thread_id = self.thread_id(d)
        S.db.run("INSERT INTO agent_runs(run_id,agent,event_id,event_type,thread_id,status,started_at) VALUES(?,?,?,?,?,?,?)",
                 (ctx.run_id, self.name, e.event_id, e.type, thread_id, "RUNNING", ctx.now))
        current_cause.set(e)      # 이 실행 안에서 발행되는 모든 이벤트의 원인이 된다
        t0, status, result = time.monotonic(), "ERROR", {}
        try:
            before = await self.before(d, ctx)
            config = {"configurable": {"thread_id": thread_id}, "run_name": f"{self.name}:{e.type}", "tags": [self.name, e.type],
                      "metadata": {"event_id": e.event_id, "event_type": e.type, "correlation_id": e.correlation_id,
                                   "causation_id": e.causation_id, "subject": e.subject, "run_id": ctx.run_id,
                                   "thread_id": thread_id}}
            async with self._slots:
                result = await self._run(self.build_input(d), ctx, config)
                for _ in range((self.spec.limits or S.cfg.limits).claim_retries):
                    fix = await self.verify(d, ctx, result, before)
                    if not fix:
                        break
                    ctx.scratch["corrections"] = ctx.scratch.get("corrections", 0) + 1
                    result = await self._run({"messages": [*result["messages"], {"role": "user", "content": fix}]}, ctx, config)
            await self.after(d, ctx, result, before)
            status = "INTERRUPTED" if result.get("__interrupt__") else "DONE"
        finally:
            usage = [m.usage_metadata for m in result.get("messages", []) if getattr(m, "usage_metadata", None)]
            sr = result.get("structured_response")
            saved = json.loads(sr.model_dump_json()) if sr is not None else None
            if self.name == "proposal" and saved is not None:
                rows = S.db.all("SELECT event_id,type,payload FROM events WHERE causation_id=? AND type IN "
                                "('ProposalCreated','ProposalUpdated','ProposalResolved','NotificationRequested') ORDER BY seq",
                                (e.event_id,))
                saved["observed_events"] = [{"event_id": row["event_id"], "type": row["type"],
                                             "payload": json.loads(row["payload"])} for row in rows]
                saved["report_conflict"] = bool(rows and "IGNORE" in saved.get("decisions", []))
            S.db.run("UPDATE agent_runs SET status=?, result=?, input_tokens=?, output_tokens=?, model_calls=?, ended_at=?, wall_seconds=?"
                     " WHERE run_id=?",
                     (status, json.dumps(saved, ensure_ascii=False) if saved is not None else None, sum(u["input_tokens"] for u in usage),
                      sum(u["output_tokens"] for u in usage), len(usage), iso(S.clock.now()), round(time.monotonic() - t0, 1),
                      ctx.run_id))


class HumanModelingConsumer(AgentConsumer):
    async def before(self, d, ctx):
        return self.S.wiki.snapshot()

    async def verify(self, d, ctx, result, before):
        sr = result.get("structured_response")
        if sr and sr.changed and not self.S.wiki.diff(before, self.S.wiki.snapshot()):
            return ("문서를 고쳤다고 했지만 /memory/ 의 파일은 하나도 바뀌지 않았습니다. 기억은 write_file 이나 edit_file 을 "
                    "실제로 호출해야 남습니다. 지금 문서를 쓰거나, 쓸 것이 없다면 changed=false 로 다시 답하세요.")
        return None

    async def after(self, d, ctx, result, before):
        S = self.S
        changed = S.wiki.diff(before, S.wiki.snapshot())
        if not changed:
            return                            # 파일이 바뀌지 않았으면 이벤트도 없다
        S.wiki.tidy(promote_after=int(S.cfg.hints.get("trait_min_observations", 0)))
        S.wiki.rebuild_index()
        sr = result.get("structured_response")
        S.bus.publish("MemoryUpdated", source=self.name, subject=d.event.subject, payload={
            "person_id": d.event.payload.get("person_id") or d.event.subject,
            "changed_documents": [f"/memory/{c}" for c in changed],
            "summary": sr.summary if sr else "", "evidence_refs": sr.evidence_refs if sr else [],
            "origin": d.event.type, "backfill": bool(d.event.payload.get("backfill"))})


class ProposalConsumer(AgentConsumer):
    """결정 보고와 실제 도구 호출을 대조한다. 말로만 한 일은 상태에 아무 흔적이 없기 때문이다."""
    NEEDS = {"CREATE": "upsert_proposal", "UPDATE": "upsert_proposal", "RESOLVE": "resolve_proposal",
             "CANCEL": "resolve_proposal", "REGISTER_WATCH": "register_watch", "SCHEDULE_CHECK": "schedule_check"}

    async def verify(self, d, ctx, result, before):
        sr = result.get("structured_response")
        if sr is None:
            return None
        done = self._ok_tools(ctx)
        missing = sorted({f"{dec} → {tool}" for dec, tool in self.NEEDS.items() if dec in sr.decisions and tool not in done})
        if "NOTIFY" in sr.decisions and not self.S.db.one(
                "SELECT 1 FROM events WHERE type='NotificationRequested' AND causation_id=?", (d.event.event_id,)):
            missing.append("NOTIFY → upsert_proposal 의 notify_stage 또는 request_notification")
        if missing:
            return ("결과에 적은 결정 중 도구 호출이 성공한 기록이 없는 것이 있습니다: " + ", ".join(missing) +
                    ". 그 도구를 지금 실제로 호출하거나, 하지 않은 일이라면 결정에서 빼고 다시 답하세요.")
        return self._loose_ends(d, done) or self._held_back(ctx) or self._gave_up(ctx, done)

    def _gave_up(self, ctx, done) -> str | None:
        """제안을 저장하려다 도구가 형식 문제로 거부하자 그대로 접었으면 한 번 되묻는다."""
        if "upsert_proposal" in done or ctx.scratch.get("asked_retry"):
            return None
        row = self.S.db.one("SELECT result FROM audit WHERE run_id=? AND tool='upsert_proposal' AND result LIKE '거부됨%' ORDER BY rowid DESC LIMIT 1",
                            (ctx.run_id,))
        if not row or row["result"].startswith("거부됨(확인 필요)"):      # 다시 판단하라고 되물은 것을 접었으면 그 판단을 따른다
            return None
        ctx.scratch["asked_retry"] = True
        return ("이번 실행에서 제안을 저장하려 했지만 도구가 거부했고, 그 뒤 저장된 제안이 없습니다. 마지막 거부 사유는 다음과 같습니다.\n"
                + row["result"][:600] + "\n거부는 글의 형식이나 넣은 값에 관한 것이지, 제안할 가치가 없다는 뜻이 아닙니다. "
                "사유대로 고쳐 다시 저장하세요. 다시 생각해 보니 제안하지 않는 것이 맞다면 그 이유를 적어 다시 답하세요.")

    def _held_back(self, ctx) -> str | None:
        """도구가 제안에 남은 일을 안내했는데 그대로 끝냈으면 한 번 되묻는다. 따를지는 에이전트가 정한다."""
        if ctx.scratch.get("asked_ready"):
            return None
        row = self.S.db.one("SELECT result FROM audit WHERE run_id=? AND tool='upsert_proposal' AND status='ok' ORDER BY rowid DESC LIMIT 1",
                            (ctx.run_id,))
        if not row or '"안내"' not in (row["result"] or ""):
            return None
        ctx.scratch["asked_ready"] = True
        if "status=READY" not in row["result"]:
            return ("방금 저장한 제안에 대해 도구가 이렇게 안내했습니다. " + json.loads(row["result"])["안내"] +
                    " 그렇게 하지 않을 이유가 있으면 그 이유를 적어 다시 답하세요.")
        return ("방금 고친 제안은 실행 대상이 예약처에서 확인됐는데 승인할 수 없는 단계로 남아 있습니다. 대화 원문에서 두 사람이 이 계획의 "
                "구체적인 내용(언제, 무엇을)에 뜻을 같이했는지 다시 보세요. 누가 먼저 말했는지는 상관없지만, 계획이 생기기 전에 나눈 "
                "막연한 바람이나 약속은 이 계획에 대한 합의가 아닙니다. 같이했으면 같은 내용으로 승인할 수 있는 단계로 올리고 알리세요. "
                "한쪽이 아직 답하지 않았다면 그대로 두고, 누구의 어떤 답이 남았는지 이유에 적어 다시 답하세요.")

    def _loose_ends(self, d, done) -> str | None:
        """전제가 사라져 제안을 취소했는데 같은 주제의 감시를 살펴보지 않았으면 한 번 되묻는다. 끌지는 에이전트가 정한다."""
        if {"cancel_watch", "register_watch"} & done:
            return None
        S = self.S
        closed = [e.payload["proposal_id"] for e in S.bus.log() if e.type == "ProposalResolved"
                  and e.causation_id == d.event.event_id and e.payload.get("outcome") == "CANCELLED"]
        left = []
        for pid in closed:
            p = S.proposals.get(pid)
            left += [f"{w['watch_id']} ({w['objective']})" for w in S.watches.active()
                     if w["proposal_id"] == pid or (w["person_id"] == p["person_id"] and w["topic"] == p["topic"])]
        if left:
            return ("방금 취소한 제안과 같은 주제의 감시가 아직 켜져 있습니다: " + "; ".join(left) +
                    ". 더 지켜볼 이유가 없으면 cancel_watch 로 끄고, 남겨 둘 이유가 있으면 그 이유를 결과에 적어 다시 답하세요.")
        return None


class WebMonitoringConsumer(AgentConsumer):
    async def verify(self, d, ctx, result, before):
        sr = result.get("structured_response")
        if sr and sr.found and "report_finding" not in self._ok_tools(ctx):
            return "found=true 라고 했지만 report_finding 이 성공한 기록이 없습니다. 실제로 보고하거나 found=false 로 다시 답하세요."
        return None

    async def after(self, d, ctx, result, before):
        S, watch_id = self.S, d.event.payload["watch_id"]
        hit = S.db.one("SELECT 1 FROM events WHERE type='WatchHit' AND causation_id=?", (d.event.event_id,))
        if S.watches.get(watch_id)["status"] == "ACTIVE":
            S.watches.mark_run(watch_id, found=bool(hit))


class ChatConsumer(AgentConsumer):
    """세션마다 스레드 하나. 승인 인터럽트에서 멈추면 요청을 기록하고 물러났다가, 사용자의 답이 오면 그 스레드를 재개한다."""

    streams = True

    def thread_id(self, d):
        return f"{self.name}:{d.event.payload['session_id']}"

    def build_input(self, d):
        S, p = self.S, d.event.payload
        if d.event.type == "UserMessage":
            PROGRESS[p["session_id"]] = []      # 새 질문마다 진행 표시를 새로 시작한다
            CITES.pop(p["session_id"], None)
            return {"messages": [{"role": "user", "content": f"(세션 {p['session_id']})\n{S.privacy.encode(p['text'])}"}]}
        row = S.db.one("SELECT * FROM approvals WHERE approval_id=?", (p["approval_id"],))
        decision = ({"type": "approve"} if p["decision"] == "approve"
                    else {"type": "reject", "message": p.get("note") or "사용자가 승인하지 않았습니다. 다시 시도하지 마세요."})
        resume = {iid: {"decisions": [decision] * n} for iid, n in json.loads(row["interrupt_ids"]).items()}
        return Command(resume=resume)

    async def verify(self, d, ctx, result, before):
        """답이 사용자에게 그대로 보이므로, 보내기 전에 글 규칙을 본다. 승인을 기다리며 멈춘 실행은 건드리지 않는다."""
        if result.get("__interrupt__"):
            return None
        rows = self.S.db.all("SELECT tool, result FROM audit WHERE run_id=? AND status='ok'", (ctx.run_id,))
        held = [r for r in rows if r["tool"] == "select_option" and not (r["result"] or "").startswith(("실패", "STOPPED"))]
        if held and not any(r["tool"] == "confirm_booking" for r in rows) and not ctx.scratch.get("asked_confirm"):
            ctx.scratch["asked_confirm"] = True      # 승인은 글이 아니라 승인 화면으로 받는다
            return ("예약 대상을 잡아 두었지만 confirm_booking 이 호출되지 않아 사용자에게 승인 화면이 뜨지 않았습니다. 글로 승인을 묻지 않습니다. "
                    "executor 에게 잡아 둔 hold_id 로 confirm_booking 을 호출하도록 다시 맡기세요. 진행하면 안 되는 이유가 있었다면 "
                    "그 이유를 사용자에게 알리는 답으로 다시 답하세요.\n잡아 둔 내역: " + held[-1]["result"][:400])
        problems = lint([self._reply(result)], self.S.clock.now()) + too_long(
            {"답": (self._reply(result), self.S.cfg.voice_limits.chat_reply)})
        if problems:
            return ("방금 답은 사용자에게 그대로 보입니다. 내용은 그대로 두고 아래만 고쳐 다시 답하세요. 도구는 다시 부르지 않습니다.\n- "
                    + "\n- ".join(problems))
        return None

    @staticmethod
    def _reply(result: dict) -> str:
        reply = result["messages"][-1].content if result.get("messages") else ""
        return "".join(b.get("text", "") for b in reply if isinstance(b, dict)) if isinstance(reply, list) else reply

    async def after(self, d, ctx, result, before):
        S, session_id = self.S, d.event.payload["session_id"]
        interrupts = result.get("__interrupt__") or []
        if interrupts:
            actions = [a for i in interrupts for a in i.value["action_requests"]]
            approval_id = f"apr_{uuid.uuid4().hex[:6]}"
            proposal_id = next((a["args"].get("proposal_id") for a in actions if a["args"].get("proposal_id")), None)
            details = [self._describe(a) for a in actions]
            with S.db.tx():
                S.db.run("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                         (approval_id, session_id, proposal_id, json.dumps(details, ensure_ascii=False),
                          json.dumps({i.id: len(i.value["action_requests"]) for i in interrupts}), "PENDING", ctx.now, None, None))
                S.bus.publish("ApprovalRequested", source=self.name, subject=session_id,
                              payload={"approval_id": approval_id, "session_id": session_id, "proposal_id": proposal_id, "actions": details})
            return
        reply = self._reply(result)
        S.db.run("INSERT INTO chat_messages(session_id,role,text,at,sources) VALUES(?,?,?,?,?)",
                 (session_id, "assistant", S.privacy.decode(reply), iso(S.clock.now()),
                  json.dumps(CITES.pop(session_id, []), ensure_ascii=False)))

    def _describe(self, action: dict) -> dict:
        """승인 화면에 보일 정확한 대상. 선점 내역에서 금액과 선택지를 읽어 붙인다."""
        out = {"tool": action["name"], "args": action["args"]}
        hold = self.S.booking.get_hold(action["args"].get("hold_id", "")) if action["name"] == "confirm_booking" else None
        if hold:
            out["target"] = {k: hold[k] for k in ("title", "date", "option", "quantity", "unit_price", "total")}
        return out


CONSUMERS = {"human_modeling": HumanModelingConsumer, "proposal": ProposalConsumer, "web_monitoring": WebMonitoringConsumer, "chat": ChatConsumer}


def consumer_class(name: str) -> type[AgentConsumer]:
    return CONSUMERS.get(name, AgentConsumer)
