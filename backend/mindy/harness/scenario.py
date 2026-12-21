"""검증 도구. 시나리오 파일의 입력을 가상 시계에 맞춰 같은 버스에 넣고, 결과 상태를 기대와 대조한다.

에이전트의 결과는 주입하지 않는다. 넣는 것은 바깥에서 일어난 일(메시지, 시간, 공고, 사용자의 결정)뿐이다.
"""
from __future__ import annotations

import fnmatch
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from mindy.app import Mindy, open_mindy
from mindy.config import apply_overrides, load_config, require_mock_adapters
from mindy.core.clock import VirtualClock, iso, parse_dt
from mindy.ports import RawMessage
from mindy.stores.proposals import OPEN


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class Report:
    name: str
    checks: list[Check] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    wall_seconds: float = 0.0
    text: str = ""

    @property
    def passed(self) -> bool:
        return all(c.ok for c in self.checks) and not self.errors


class ScenarioRunner:
    def __init__(self, path: Path, *, verbose: bool = True) -> None:
        self.spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.name, self.verbose = self.spec["name"], verbose
        self.report = Report(self.name)
        self._lines: list[str] = []
        self._seen_seq = 0

    def say(self, line: str = "") -> None:
        self._lines.append(line)
        if self.verbose:
            print(line, flush=True)

    # ---- 실행
    async def run(self) -> Report:
        cfg = load_config(allow_local_adapters=False)
        run_dir = cfg.root / "data" / "runs" / self.name
        cfg = load_config(data_dir=run_dir, allow_local_adapters=False)
        apply_overrides(cfg, self.spec.get("config", {}))
        require_mock_adapters(cfg)
        shutil.rmtree(run_dir, ignore_errors=True)          # 검증 후 초기화: 매번 빈 상태에서 시작한다
        os.environ["LANGSMITH_PROJECT"] = f"{cfg.tracing.project}-scenarios"
        self.tz = cfg.runtime.timezone
        clock = VirtualClock(parse_dt(self.spec["start"], self.tz))
        t0 = time.monotonic()
        self.say(f"# 시나리오: {self.name}\n\n{self.spec.get('description', '').strip()}\n")
        async with open_mindy(cfg, clock) as m:
            self.m, self.S, self.clock = m, m.S, clock
            self._seed(self.spec.get("seed", {}))
            for step in self.spec["steps"]:
                (kind, arg), = step.items()
                try:
                    await getattr(self, f"_step_{kind}")(arg)
                except AssertionError as e:      # 앞 단계가 어긋나 이 단계를 할 수 없다. 기록하고 다음으로 간다
                    self.report.errors.append(str(e))
                    self.say(f"  - ❌ 단계를 수행할 수 없습니다: {e}")
                self._flush_errors()
            self._summary()
        self.report.wall_seconds = round(time.monotonic() - t0, 1)
        self.report.text = "\n".join(self._lines)
        (run_dir / "report.md").write_text(self.report.text, encoding="utf-8")
        return self.report

    def _seed(self, seed: dict) -> None:
        S = self.S
        for p in seed.get("people", []):
            S.people.upsert(**p)
        for k, v in seed.get("preferences", {}).items():
            S.prefs.set(k, v)
        if "world" in seed:
            S.world.save(seed["world"])
        for rel, content in seed.get("wiki", {}).items():
            f = S.wiki.root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content, encoding="utf-8")
        S.wiki.rebuild_index()
        history = seed.get("history", [])                    # 이미 처리가 끝난 지난 대화. 이벤트를 내지 않는다
        ids = [S.messages.add(source="seed", person_id=h["person"], sender="self" if h["from"] == "me" else "other",
                              ts=parse_dt(h["at"], self.tz), text=S.privacy.encode(h["text"]), msg_id=h.get("id"), backfill=True)
               for h in history]
        if ids:
            S.messages.assign_batch(ids)
        for w in seed.get("watches", []):
            S.watches.register(person_id=w.get("person"), topic=w["topic"], objective=w["objective"], sources=w.get("sources", []),
                               queries=w.get("queries", []), interval_hours=w.get("interval_hours"), proposal_id=None)
            S.db.run("UPDATE watches SET next_run_at=?", (iso(parse_dt(w.get("next_run_at", "2099-01-01T00:00"), self.tz)),))
        for p in seed.get("proposals", []):
            S.proposals.create(person_id=p["person"], topic=p["topic"], kind=p["kind"], title=p["title"],
                               status=p.get("status", "PROPOSED"), body=p["body"], source="seed")
        self._seen_seq = S.db.one("SELECT COALESCE(MAX(seq),0) s FROM events")["s"]

    # ---- 단계
    async def _settle(self) -> None:
        await self.m.settle()
        self._print_new()

    async def _step_note(self, text: str) -> None:
        self.say(f"\n## {text}\n")

    async def _step_say(self, a: dict) -> None:
        self.S.inbox.push_message(RawMessage(source="mocktalk", room=a["room"], sender="self" if a["from"] == "me" else "other",
                                             ts=self.clock.now(), text=a["text"]))
        self.say(f"- `{iso(self.clock.now())[5:16]}` 💬 {a['room']} · {'나' if a['from'] == 'me' else '상대'}: {a['text']}")
        self.S.collector.poll()

    async def _step_call(self, a: dict) -> None:
        """통화 기록 한 줄. 내용은 없고 방향과 길이만 있다."""
        self.S.inbox.push_message(RawMessage(source="phone", room=a["room"], sender="self" if a["from"] == "me" else "other",
                                             ts=self.clock.now(), text="", kind="call",
                                             meta={"minutes": a.get("minutes", 0), "missed": a.get("missed", False)}))
        how = "받지 못함" if a.get("missed") else f"{a.get('minutes', 0)}분"
        self.say(f"- `{iso(self.clock.now())[5:16]}` 📞 {a['room']} · {'내가 건 전화' if a['from'] == 'me' else '걸려 온 전화'} · {how}")
        self.S.collector.poll()

    async def _step_story(self, a: dict) -> None:
        """상대가 스토리를 올린다. seen 이 거짓이면 사용자가 볼 때까지 Mindy 에게 오지 않는다."""
        sid = a.get("id") or f"story_{len(self.S.inbox.message_sources['stories'].posts()) + 1:02d}"
        self.S.inbox.push_message(RawMessage(source="mockgram", room=a["room"], sender="other", ts=self.clock.now(),
                                             text=a.get("text", ""), external_id=sid, kind="story",
                                             meta={"image": a.get("image", ""), "alt": a.get("alt", ""), "seen": a.get("seen", False)}),
                                  via="stories")
        self.say(f"- `{iso(self.clock.now())[5:16]}` 📸 {a['room']} 스토리 · {a.get('text') or a.get('alt', '')}"
                 + (" (사용자가 봄)" if a.get("seen") else " (아직 안 봄)"))
        self.S.collector.poll()

    async def _step_see_stories(self, room: str) -> None:
        n = self.S.inbox.message_sources["stories"].mark_seen(room)
        self.say(f"- 👀 사용자가 {room} 스토리 {n}개를 끝까지 봄")
        self.S.collector.poll()

    async def _step_choose(self, a: dict) -> None:
        """사용자가 제안의 후보 중 하나를 고른다. match 는 후보 이름의 일부."""
        pid = self._ref(a["proposal"])
        options = (self.S.proposals.get(pid)["body"].get("choices") or {}).get("options", [])
        pick = next((o for o in options if o["ref"] == a.get("ref") or (a.get("match") and a["match"] in o["title"])),
                    options[0] if options and a.get("or_first") else None)
        if pick is None:
            self.report.errors.append(f"고를 후보가 없습니다: {a} ({[o['title'] for o in options]})")
            self.say(f"  - ❌ 고를 후보가 없습니다: {a}")
            return
        self.S.inbox.choose(pid, pick["ref"])
        self.say(f"- ✋ 사용자 선택: {pick['title']}")

    async def _step_advance(self, a: dict) -> None:
        self.clock.advance(**a)
        self.say(f"- ⏱ 시계 +{a} → `{iso(self.clock.now())[:16]}`")
        await self._settle()

    async def _step_goto(self, when: str) -> None:
        self.clock.set(parse_dt(when, self.tz))
        self.say(f"- ⏱ 시계 → `{iso(self.clock.now())[:16]}`")
        await self._settle()

    async def _step_settle(self, _: Any) -> None:
        await self._settle()

    async def _step_world(self, a: dict) -> None:
        def fn(d):
            entry = next(e for e in d[a["collection"]] if e["id"] == a["id"])
            entry.update(a["set"])
        self.S.world.mutate(fn)
        self.say(f"- 🌐 바깥 세계: {a['collection']}/{a['id']} ← {a['set']}")

    async def _step_profile(self, a: dict) -> None:
        self.S.inbox.profile(**a)
        self.say(f"- 👤 온보딩 입력: {a}")

    async def _step_chat(self, a: dict) -> None:
        session = self._ref(a["session"])
        self.S.inbox.user_message(session, a["text"])
        self.say(f"- 🗨 세션 {session} · 사용자: {a['text']}")
        await self.m.runtime.drain()
        self._print_new()
        reply = self.S.db.one("SELECT text FROM chat_messages WHERE session_id=? AND role='assistant' ORDER BY id DESC LIMIT 1", (session,))
        pending = self.S.db.one("SELECT * FROM approvals WHERE session_id=? AND status='PENDING'", (session,))
        if pending:
            self.say(f"  - ⏸ 승인 대기: {pending['actions']}")
        elif reply:
            self.say(f"  - Mindy: {reply['text']}")

    async def _step_approval(self, a: dict) -> None:
        session = self._ref(a["session"])
        row = self.S.db.one("SELECT * FROM approvals WHERE session_id=? AND status='PENDING' ORDER BY created_at DESC LIMIT 1", (session,))
        if row is None:
            self.report.errors.append(f"승인 대기가 없습니다 (세션 {session})")
            self.say("  - ❌ 승인 대기가 없습니다")
            return
        self.S.inbox.answer_approval(row["approval_id"], a["answer"] == "approve", a.get("note", ""))
        self.say(f"- ✋ 사용자 {'승인' if a['answer'] == 'approve' else '거부'}")
        await self.m.runtime.drain()
        self._print_new()
        reply = self.S.db.one("SELECT text FROM chat_messages WHERE session_id=? AND role='assistant' ORDER BY id DESC LIMIT 1", (session,))
        if reply:
            self.say(f"  - Mindy: {reply['text']}")

    async def _step_reject(self, a: dict) -> None:
        pid = self._ref(a["proposal"])
        self.S.inbox.reject(pid, a.get("reason", ""))
        self.say(f"- ✋ 사용자 거절: {pid} · 사유: {a.get('reason', '')}")
        await self.m.runtime.drain()
        self._print_new()

    async def _step_snooze(self, a: dict) -> None:
        pid = self._ref(a["proposal"])
        self.S.inbox.snooze(pid, iso(parse_dt(a["until"], self.tz)))
        self.say(f"- ✋ 사용자 미루기: {pid} → {a['until']}")

    async def _step_stop(self, a: dict) -> None:
        self.S.inbox.stop(self._ref(a["session"]))
        self.say("- ✋ 사용자 중지")

    async def _step_expect(self, a: dict) -> None:
        name = a.pop("name")
        problems = [msg for key, want in a.items() for msg in getattr(self, f"_check_{key}")(want)]
        ok = not problems
        self.report.checks.append(Check(name, ok, "; ".join(problems)))
        self.say(f"- {'✅' if ok else '❌'} **{name}**" + ("" if ok else f" — {'; '.join(problems)}"))

    def _ref(self, ref: str) -> str:
        """$open(p_x): 그 사람의 열린 제안, $last(p_x): 가장 최근 제안."""
        if not ref.startswith("$"):
            return ref
        fn, person = ref[1:].rstrip(")").split("(")
        props = self.S.proposals.list(person_id=person, include_closed=(fn == "last"))
        if not props:
            raise AssertionError(f"{ref}: 제안이 없습니다")
        return props[-1]["proposal_id"]

    # ---- 기대 대조. 각 함수는 어긋난 점의 목록을 돌려준다
    def _check_proposals(self, w: dict) -> list[str]:
        props = self.S.proposals.list(person_id=w.get("person"), include_closed=True)
        if "kind" in w:
            props = [p for p in props if p["kind"] == w["kind"]]
        if "status_in" in w:
            props = [p for p in props if p["status"] in w["status_in"]]
        out = []
        if "count" in w and len(props) != w["count"]:
            out.append(f"제안 수 {len(props)} ≠ {w['count']} ({[(p['proposal_id'], p['kind'], p['status']) for p in props]})")
        for p in props:
            blob = json.dumps(p["body"], ensure_ascii=False) + p["title"]
            if "min_version" in w and p["version"] < w["min_version"]:
                out.append(f"{p['proposal_id']} 버전 v{p['version']} < v{w['min_version']}")
            for needle in w.get("contains_all", []):
                if needle not in blob:
                    out.append(f"{p['proposal_id']} 에 '{needle}' 없음")
            if "contains_any" in w and not any(n in blob for n in w["contains_any"]):
                out.append(f"{p['proposal_id']} 에 {w['contains_any']} 중 어느 것도 없음")
            for needle in w.get("lacks", []):
                if needle in blob:
                    out.append(f"{p['proposal_id']} 에 '{needle}' 이 있음")
            ch = w.get("choices")
            if ch is not None:
                c = p["body"].get("choices") or {}
                titles = " | ".join(o["title"] + " " + o.get("snippet", "") for o in c.get("options", []))
                if len(c.get("options", [])) < ch.get("min", 2):
                    out.append(f"{p['proposal_id']} 후보 {len(c.get('options', []))}개 < {ch.get('min', 2)}개")
                if "any" in ch and not any(n in titles for n in ch["any"]):
                    out.append(f"{p['proposal_id']} 후보에 {ch['any']} 중 어느 것도 없음 ({titles[:80]})")
                out += [f"{p['proposal_id']} 후보에 '{n}' 이 있음" for n in ch.get("lacks", []) if n in titles]
                if "selected" in ch:
                    sel = next((o["title"] for o in c.get("options", []) if o["ref"] == c.get("selected")), None)
                    if (ch["selected"] is None) != (sel is None) or (sel and ch["selected"] not in sel):
                        out.append(f"{p['proposal_id']} 고른 후보 {sel} ≠ {ch['selected']}")
            if "ask_them" in w:
                n = len(p["body"].get("ask_them") or [])
                if not (w["ask_them"].get("min", 0) <= n <= w["ask_them"].get("max", 99)):
                    out.append(f"{p['proposal_id']} 상대에게 물어볼 것 {n}개 ({p['body'].get('ask_them')})")
            if "source_kinds" in w:
                kinds = {s["kind"] for s in p["body"].get("sources", [])}
                out += [f"{p['proposal_id']} 출처에 {k} 없음 ({sorted(kinds)})" for k in w["source_kinds"] if k not in kinds]
            for k, v in w.get("execution", {}).items():
                if (p["body"].get("execution") or {}).get(k) != v:
                    out.append(f"{p['proposal_id']} execution.{k}={(p['body'].get('execution') or {}).get(k)} ≠ {v}")
        return out

    def _check_watches(self, w: dict) -> list[str]:
        rows = self.S.db.all("SELECT * FROM watches")
        active, closed = [r for r in rows if r["status"] == "ACTIVE"], [r for r in rows if r["status"] == "CLOSED"]
        out = []
        if "active" in w and len(active) != w["active"]:
            out.append(f"활성 Watch {len(active)} ≠ {w['active']}")
        if "active_min" in w and len(active) < w["active_min"]:
            out.append(f"활성 Watch {len(active)} < {w['active_min']}")
        if "closed_min" in w and len(closed) < w["closed_min"]:
            out.append(f"닫힌 Watch {len(closed)} < {w['closed_min']}")
        for needle in w.get("no_person_refs", []):
            if any(needle in (r["objective"] + r["queries"] + r["topic"]) for r in rows):
                out.append(f"Watch 에 사람 표현 '{needle}' 이 있음")
        return out

    def _check_checks(self, w: dict) -> list[str]:
        rows = self.S.db.all("SELECT * FROM checks")
        out = []
        for key, status in (("scheduled_min", "SCHEDULED"), ("fired_min", "FIRED")):
            n = sum(r["status"] == status for r in rows)
            if key in w and n < w[key]:
                out.append(f"{status} Check {n} < {w[key]}")
        if "due_between" in w:
            lo, hi = (iso(parse_dt(x, self.tz)) for x in w["due_between"])
            if not any(lo <= r["due_at"] <= hi for r in rows):
                out.append(f"{lo}~{hi} 사이의 Check 없음 ({[r['due_at'] for r in rows]})")
        return out

    def _check_notifications(self, w: dict) -> list[str]:
        rows = self.S.db.all("SELECT * FROM notifications")
        sent = [r for r in rows if r["status"] == "SENT"]
        out = []
        if "sent" in w and len(sent) != w["sent"]:
            out.append(f"보낸 알림 {len(sent)} ≠ {w['sent']} ({[(r['stage'], r['status'], r['status_reason']) for r in rows]})")
        if "sent_max" in w and len(sent) > w["sent_max"]:
            out.append(f"보낸 알림 {len(sent)} > {w['sent_max']}")
        if "held" in w and sum(r["status"] == "HELD" for r in rows) != w["held"]:
            out.append(f"보류 알림 {sum(r['status'] == 'HELD' for r in rows)} ≠ {w['held']}")
        if "stages" in w and sorted(r["stage"] for r in sent) != sorted(w["stages"]):
            out.append(f"보낸 알림 단계 {sorted(r['stage'] for r in sent)} ≠ {sorted(w['stages'])}")
        for person, n in w.get("sent_for", {}).items():       # 사람별로 보낸 알림 수
            ids = {p["proposal_id"] for p in self.S.proposals.list(person_id=person, include_closed=True)}
            got = sum(r["proposal_id"] in ids for r in sent)
            if got != n:
                out.append(f"{person} 에 대한 알림 {got} ≠ {n}")
        return out

    def _check_events(self, w: dict) -> list[str]:
        types = [e.type for e in self.S.bus.log()]
        out = [f"{t} 이벤트 없음" for t in w.get("has", []) if t not in types]
        out += [f"{t} 이벤트가 있음" for t in w.get("lacks", []) if t in types]
        out += [f"{t} {types.count(t)}회 ≠ {n}회" for t, n in w.get("count", {}).items() if types.count(t) != n]
        return out

    def _check_wiki(self, w: dict) -> list[str]:
        files = [f for f in self.S.wiki.files() if fnmatch.fnmatch(str(f.relative_to(self.S.wiki.root)), w.get("file", "*"))]
        text = "\n".join(f.read_text(encoding="utf-8") for f in files)
        out = [] if files else [f"{w.get('file')} 에 맞는 문서 없음"]
        out += [f"Wiki 에 '{n}' 없음" for n in w.get("contains_all", []) if n not in text]
        if "contains_any" in w and not any(n in text for n in w["contains_any"]):
            out.append(f"Wiki 에 {w['contains_any']} 중 어느 것도 없음")
        out += [f"Wiki 에 '{n}' 이 있음" for n in w.get("lacks", []) if n in text]
        return out

    def _check_last_run(self, w: dict) -> list[str]:
        row = self.S.db.one("SELECT * FROM agent_runs WHERE agent=? AND event_type=? ORDER BY started_at DESC, rowid DESC LIMIT 1",
                            (w["agent"], w["event"]))
        if row is None:
            return [f"{w['agent']} 가 {w['event']} 를 처리한 기록 없음"]
        result = json.loads(row["result"] or "{}")
        out = []
        if "decisions" in w and sorted(result.get("decisions", [])) != sorted(w["decisions"]):
            out.append(f"결정 {result.get('decisions')} ≠ {w['decisions']} (사유: {result.get('reason')})")
        if "decisions_include" in w and not set(w["decisions_include"]) <= set(result.get("decisions", [])):
            out.append(f"결정 {result.get('decisions')} 에 {w['decisions_include']} 없음")
        if "changed" in w and result.get("changed") != w["changed"]:
            out.append(f"changed={result.get('changed')} ≠ {w['changed']} ({result.get('summary')})")
        return out

    def _check_executions(self, w: dict) -> list[str]:
        d = self.S.world.load()
        out = []
        if "bookings" in w and len(d["bookings"]) != w["bookings"]:
            out.append(f"예약 {len(d['bookings'])}건 ≠ {w['bookings']}건")
        if "option" in w and not all(b["option"] == w["option"] for b in d["bookings"]):
            out.append(f"예약 옵션 {[b['option'] for b in d['bookings']]} ≠ {w['option']}")
        mine = [e for e in d["calendar"] if e.get("by") == "mindy"]
        if "calendar_added" in w and len(mine) != w["calendar_added"]:
            out.append(f"캘린더 등록 {len(mine)}건 ≠ {w['calendar_added']}건")
        return out

    def _check_approvals(self, w: dict) -> list[str]:
        n = self.S.db.one("SELECT COUNT(*) n FROM approvals WHERE status='PENDING'")["n"]
        return [f"대기 중인 승인 {n} ≠ {w['pending']}"] if "pending" in w and n != w["pending"] else []

    def _check_chat(self, w: dict) -> list[str]:
        row = self.S.db.one("SELECT text, sources FROM chat_messages WHERE session_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                            (self._ref(w["session"]),))
        if row is None:
            return ["Mindy 의 답이 없음"]
        out = []
        if "contains_any" in w and not any(n in row["text"] for n in w["contains_any"]):
            out.append(f"답에 {w['contains_any']} 중 어느 것도 없음: {row['text'][:120]}")
        kinds = {s["kind"] for s in json.loads(row["sources"])}
        out += [f"답에 붙은 근거에 {k} 없음 ({sorted(kinds)})" for k in w.get("source_kinds", []) if k not in kinds]
        if "http" in row["text"] and w.get("no_url"):
            out.append("답의 글에 주소가 그대로 있음")
        return out

    # ---- 출력
    def _print_new(self) -> None:
        S = self.S
        for e in S.bus.log(self._seen_seq):
            self._seen_seq = e.seq
            brief = {k: v for k, v in e.payload.items() if k in (
                "batch_id", "count", "summary", "changed_documents", "watch_id", "title", "proposal_id", "version", "status",
                "outcome", "reason", "stage", "decision", "objective", "days_silent", "change_summary", "statement", "instruction",
                "approval_id")}
            self.say(f"  - `{e.occurred_at[5:16]}` **{e.type}** ← {e.source} · {e.subject or '-'} {json.dumps(brief, ensure_ascii=False)[:230]}")
            for r in S.db.all("SELECT * FROM agent_runs WHERE event_id=? ORDER BY started_at", (e.event_id,)):
                res = json.loads(r["result"]) if r["result"] else {}
                verdict = res.get("decisions") or ("changed" if res.get("changed") else res.get("found"))
                why = res.get("reason") or res.get("summary") or ""
                tools = [a["tool"] for a in S.db.all("SELECT tool FROM audit WHERE run_id=? ORDER BY id", (r["run_id"],))]
                self.say(f"    - ▸ {r['agent']} [{r['status']}, {r['wall_seconds']}s, {r['input_tokens']}+{r['output_tokens']} tok] "
                         f"{verdict if verdict is not None else ''} {why[:260]}")
                if res.get("report_conflict"):
                    kinds = ", ".join(e["type"] for e in res.get("observed_events", []))
                    self.say(f"      - ⚠ 최종 모델 보고와 실행 중 발생 이벤트가 다릅니다: {kinds}")
                if tools:
                    self.say(f"      - 도구: {' → '.join(tools)}")
        for n in S.db.all("SELECT * FROM notifications WHERE status IN ('SENT','SUPPRESSED','HELD') ORDER BY id"):
            key = (n["id"], n["status"])
            if key not in getattr(self, "_seen_notifs", set()):
                self.__dict__.setdefault("_seen_notifs", set()).add(key)
                mark = {"SENT": "🔔 알림 발송", "HELD": "⏳ 알림 보류", "SUPPRESSED": "🔕 알림 억제"}[n["status"]]
                self.say(f"  - {mark} [{n['stage']}] {S.privacy.decode(n['title'])}" + (f" ({n['status_reason']})" if n["status_reason"] else ""))

    def _flush_errors(self) -> None:
        for consumer, etype, tb in self.m.runtime.errors:
            self.report.errors.append(f"{consumer}/{etype}: {tb.strip().splitlines()[-1]}")
            self.say(f"  - ❌ 실행 오류 {consumer}/{etype}\n```\n{tb[-1500:]}\n```")
        self.m.runtime.errors.clear()

    def _summary(self) -> None:
        S = self.S
        self.say("\n## 끝난 뒤의 상태\n")
        for p in S.proposals.list(include_closed=True):
            self.say(f"- 제안 {p['proposal_id']} [{p['status']}, v{p['version']}, {p['kind']}] {S.privacy.decode(p['title'])}")
            for v in S.proposals.versions(p["proposal_id"]):
                self.say(f"  - v{v['version']}: {v['change_summary']}")
        for w in S.db.all("SELECT * FROM watches"):
            self.say(f"- Watch {w['watch_id']} [{w['status']}] {w['objective']}" + (f" (종료: {w['closed_reason']})" if w["closed_reason"] else ""))
        for c in S.db.all("SELECT * FROM checks"):
            self.say(f"- Check {c['check_id']} [{c['status']}] {c['due_at'][:16]} {c['objective']}")
        for f in S.wiki.files():
            self.say(f"\n<details><summary>Wiki {f.relative_to(S.wiki.root)}</summary>\n\n```markdown\n{f.read_text(encoding='utf-8').strip()}\n```\n</details>")
        t = S.db.one("SELECT COUNT(*) n, COALESCE(SUM(input_tokens),0) i, COALESCE(SUM(output_tokens),0) o FROM agent_runs")
        self.say(f"\n에이전트 실행 {t['n']}회, 토큰 입력 {t['i']:,} / 출력 {t['o']:,}")
        passed = sum(c.ok for c in self.report.checks)
        self.say(f"\n**기대 {passed}/{len(self.report.checks)} 통과" + (f", 실행 오류 {len(self.report.errors)}건" if self.report.errors else "") + "**")
