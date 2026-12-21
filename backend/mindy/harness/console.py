"""검증 콘솔. 시나리오의 시작 상태를 불러와, 브라우저에서 직접 메시지를 보내고 시계를 돌리며 확인한다.

    python -m mindy.harness.console [포트]

시나리오 실행기와 같은 단계 함수를 쓴다. 넣는 것은 바깥에서 일어난 일뿐이고 에이전트의 결과는 주입하지 않는다.
"""
from __future__ import annotations

import asyncio
import copy
import json
import re
import os
import shutil
import sys
import threading
import time
import traceback
from contextlib import AsyncExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mindy.app import open_mindy
from mindy.config import apply_overrides, load_config, require_mock_adapters
from mindy.core.clock import VirtualClock, iso, parse_dt
from mindy.harness import mockweb
from mindy.harness.scenario import ScenarioRunner
from mindy.privacy.pseudonym import is_title

ROOT = Path(__file__).resolve().parents[2]
PAGE = Path(__file__).with_name("console.html")
from mindy.agents.middleware import PROGRESS, STREAM

URL = re.compile(r"https?://[^\s)\]>\"']+[^\s)\]>\"'.,]")
APP_ROOMS = {"지은": "jieun", "현우": "hyunwoo", "엄마": "mom", "태윤": "taeyun"}   # iOS 목업 앱이 쓰는 대화방 ID
AUTO_IDLE_SECONDS = 4      # 마지막 메시지 뒤 이만큼 조용하면 시계를 자동으로 돌린다
AUTO_ADVANCE = {"minutes": 3}
ACTIONS = {"say", "call", "story", "see_stories", "choose", "advance", "goto", "world", "chat", "approval", "reject", "profile",
           "settle"}


class Console:
    def __init__(self, port: int = 8765) -> None:
        self.port = port
        self.r: ScenarioRunner | None = None
        self.stack: AsyncExitStack | None = None
        self.lock = asyncio.Lock()
        self.busy: str | None = None
        self.queued = 0
        self.steps: list[dict] = []
        self.pos = 0
        self.results: dict[int, dict] = {}
        self.errors: list[str] = []
        self.auto = True            # 메시지가 온 뒤 시계를 자동으로 돌릴지
        self.dirty_at: float | None = None
        self.read_at: dict[str, str] = {}
        self.user_name = ""
        self.remote: dict[str, list[str]] = {}      # 앱이 받아 갈 조작 명령 (시뮬레이터를 밖에서 움직일 때)
        self.remote_lock = threading.Lock()

    async def autopilot(self) -> None:
        """폰에서 메시지를 보내면 사람이 시계를 돌리지 않아도 Mindy 가 읽도록, 잠잠해지면 시계를 조금 돌린다."""
        while True:
            await asyncio.sleep(1)
            try:
                if not (self.auto and self.r and not self.busy and not self.queued):
                    continue
                held = self.r.S.db.one("SELECT COUNT(*) n FROM notifications WHERE status='HELD'")["n"]
                idle = self.dirty_at is not None and time.monotonic() - self.dirty_at > AUTO_IDLE_SECONDS
                if idle or (held and self.dirty_at is None):
                    self.dirty_at = None
                    await self.act("advance", dict(AUTO_ADVANCE))
            except Exception:       # noqa: BLE001
                traceback.print_exc()

    def room_of(self, app_id: str) -> str | None:
        for p in self.r.S.people.list():
            if APP_ROOMS.get(p["display_name"], p["person_id"]) == app_id:
                return p["display_name"]
        return None

    # ---- 불러오기
    async def load(self, name: str) -> None:
        if self.stack:
            await self.stack.aclose()
            self.stack = self.r = None
        r = ScenarioRunner(ROOT / "scenarios" / f"{name}.yaml", verbose=False)
        cfg = load_config(allow_local_adapters=False)
        run_dir = cfg.root / "data" / "runs" / "console"
        cfg = load_config(data_dir=run_dir, allow_local_adapters=False)
        apply_overrides(cfg, r.spec.get("config", {}))
        if os.environ.get("MINDY_SIMULATOR_PUSH") == "1":
            cfg.adapters.notifier = "simulator"
            if os.environ.get("MINDY_SIMULATOR_PUSH_SHOW_DETAILS") == "1":
                cfg.notification.lockscreen_generic = False
        require_mock_adapters(cfg)
        shutil.rmtree(run_dir, ignore_errors=True)
        # 가상 정보원과 브라우저 미리보기는 이 콘솔이 제공한다.
        cfg.web.base_url = f"http://127.0.0.1:{self.port}"
        os.environ["LANGSMITH_PROJECT"] = f"{cfg.tracing.project}-console"
        r.tz = cfg.runtime.timezone
        clock = VirtualClock(parse_dt(r.spec["start"], r.tz))
        self.stack = AsyncExitStack()
        m = await self.stack.enter_async_context(open_mindy(cfg, clock))
        r.m, r.S, r.clock = m, m.S, clock
        r._seed(r.spec.get("seed", {}))
        self.r, self.steps, self.pos, self.results, self.errors = r, r.spec["steps"], 0, {}, []

    # ---- 동작
    async def act(self, kind: str, arg) -> None:
        self.queued += 1
        async with self.lock:
            self.queued -= 1
            self.busy = kind
            try:
                if kind == "load":
                    await self.load(arg)
                    if self.user_name:
                        self.r.S.prefs.set("user_name", self.user_name)
                elif kind == "name":      # 앱의 첫 화면에서 받은 이름. 시나리오를 다시 올려도 남는다
                    self.user_name = str(arg).strip()
                    if self.r:
                        self.r.S.prefs.set("user_name", self.user_name)
                elif kind == "next":
                    await self._next(until_expect=bool(arg))
                elif kind == "auto":
                    self.auto = bool(arg)
                elif kind in ACTIONS:
                    await getattr(self.r, f"_step_{kind}")(arg)
                    if kind in ("say", "call", "story", "see_stories"):
                        self.dirty_at = time.monotonic()
                    elif kind in ("advance", "goto"):
                        self.dirty_at = None
                else:
                    raise ValueError(f"모르는 동작: {kind}")
                self._collect_errors()
            except Exception as e:      # noqa: BLE001  콘솔은 죽지 않고 화면에 보여 준다
                self.errors.append(f"{kind}: {type(e).__name__}: {e}")
                traceback.print_exc()
            finally:
                self.busy = None

    async def _next(self, until_expect: bool) -> None:
        while self.pos < len(self.steps):
            i, step = self.pos, self.steps[self.pos]
            self.pos += 1
            (kind, arg), = step.items()
            if kind == "note":
                continue
            self.busy = f"단계 {i + 1}: {kind}"
            await getattr(self.r, f"_step_{kind}")(copy.deepcopy(arg))
            if kind == "expect":
                c = self.r.report.checks[-1]
                self.results[i] = {"ok": c.ok, "detail": c.detail}
                return
            if not until_expect:
                return

    def _collect_errors(self) -> None:
        for consumer, etype, tb in self.r.m.runtime.errors:
            self.errors.append(f"{consumer}/{etype}: {tb.strip().splitlines()[-1]}")
        self.r.m.runtime.errors.clear()
        self.errors += self.r.report.errors
        self.r.report.errors.clear()

    # ---- 화면에 줄 상태
    def state(self) -> dict:
        r = self.r
        base = {"busy": self.busy, "queued": self.queued, "errors": self.errors[-8:], "auto": self.auto,
                "scenarios": sorted(p.stem for p in (ROOT / "scenarios").glob("*.yaml"))}
        if r is None:
            return {**base, "loaded": None}
        S, dec = r.S, r.S.privacy.decode
        J = lambda t: json.loads(t) if t else None                                   # noqa: E731
        D = lambda obj: json.loads(dec(json.dumps(obj, ensure_ascii=False)))        # noqa: E731
        people = S.people.list()
        proposals = []
        for p in S.proposals.list(include_closed=True):
            proposals.append({**D({k: p[k] for k in ("proposal_id", "kind", "title", "status", "version", "body")}),
                              "proposal_id": p["proposal_id"], "person_id": p["person_id"],
                              "versions": [{"version": v["version"], "change": dec(v["change_summary"] or "")}
                                           for v in S.proposals.versions(p["proposal_id"])],
                              "decisions": [dict(x) for x in S.db.all(
                                  "SELECT at,actor,decision,reason FROM proposal_decisions WHERE proposal_id=? ORDER BY id",
                                  (p["proposal_id"],))]})
        activity = []
        for e in S.db.all("SELECT * FROM events ORDER BY seq DESC LIMIT 120"):
            runs = []
            for a in S.db.all("SELECT * FROM agent_runs WHERE event_id=? ORDER BY started_at", (e["event_id"],)):
                res = J(a["result"]) or {}
                runs.append({"agent": a["agent"], "status": a["status"], "seconds": a["wall_seconds"],
                             "tokens": (a["input_tokens"] or 0) + (a["output_tokens"] or 0),
                             "verdict": res.get("decisions") or ("changed" if res.get("changed") else None)
                             or ("found" if res.get("found") else None),
                             "report_conflict": res.get("report_conflict", False),
                             "observed_events": res.get("observed_events", []),
                             "why": res.get("reason") or res.get("summary") or "",
                             "tools": [t["tool"] for t in S.db.all("SELECT tool FROM audit WHERE run_id=? ORDER BY id", (a["run_id"],))]})
            activity.append({"seq": e["seq"], "at": e["occurred_at"][5:16], "type": e["type"], "source": e["source"],
                             "subject": e["subject"], "payload": J(e["payload"]), "runs": runs})
        world = S.world.load()
        tok = S.db.one("SELECT COUNT(*) n, COALESCE(SUM(input_tokens),0) i, COALESCE(SUM(output_tokens),0) o FROM agent_runs")
        steps = []
        for i, step in enumerate(self.steps):
            (kind, arg), = step.items()
            steps.append({"i": i, "kind": kind, "arg": arg, "done": i < self.pos, "result": self.results.get(i)})
        return {
            **base, "loaded": r.name, "description": r.spec.get("description", ""), "now": iso(r.clock.now()),
            "weekday": "월화수목금토일"[r.clock.now().weekday()], "steps": steps, "pos": self.pos,
            "people": [{k: p[k] for k in ("person_id", "display_name", "relation", "cadence_days", "birthday")} for p in people],
            "preferences": S.prefs.all(),
            "messages": [{"person_id": m["person_id"], "me": m["sender"] == "self", "at": m["ts"][5:16], "text": dec(m["text"]),
                          "id": m["msg_id"], "old": bool(m["backfill"])} for m in S.db.all("SELECT * FROM messages ORDER BY ts, seq")],
            "proposals": proposals,
            "notifications": [{**dict(n), "title": dec(n["title"]), "body": dec(n["body"])}
                              for n in S.db.all("SELECT * FROM notifications ORDER BY id DESC")],
            "approvals": [{"approval_id": a["approval_id"], "session_id": a["session_id"], "actions": J(a["actions"]), "status": a["status"]}
                          for a in S.db.all("SELECT * FROM approvals ORDER BY created_at")],
            "chat": [{"session_id": c["session_id"], "role": c["role"], "text": dec(c["text"]), "at": c["at"][5:16]}
                     for c in S.db.all("SELECT * FROM chat_messages ORDER BY id")],
            "watches": [{**dict(w), "queries": J(w["queries"]), "sources": J(w["sources"]), "known": J(w["known"])}
                        for w in S.db.all("SELECT * FROM watches ORDER BY created_at")],
            "checks": [dict(c) for c in S.db.all("SELECT * FROM checks ORDER BY due_at")],
            "wiki": [{"path": str(f.relative_to(S.wiki.root)), "text": f.read_text(encoding="utf-8")} for f in S.wiki.files()],
            "activity": activity,
            "world": {"listings": world["listings"], "web": world["web"], "places": world["places"],
                      "bookings": world["bookings"], "calendar": world["calendar"]},
            "totals": {"runs": tok["n"], "input": tok["i"], "output": tok["o"]},
        }


    # ---- iOS Mindy 앱에 줄 상태
    def app_state(self) -> dict:
        r = self.r
        if r is None:
            return {"loaded": False, "busy": bool(self.busy)}
        S, dec = r.S, r.S.privacy.decode
        J = lambda t: json.loads(t) if t else None                                   # noqa: E731
        people = {p["person_id"]: p for p in S.people.list()}
        world = S.world.load()
        proposals, links = [], {}      # links: 주소 → 미리보기. 대화의 답에 나온 주소도 같은 카드로 보인다
        for p in S.proposals.list(include_closed=True):
            b, person = p["body"], people.get(p["person_id"], {})
            name = person.get("display_name", p["person_id"])
            quote = source = None
            for ref in b.get("evidence_refs", []):
                m = S.db.one("SELECT * FROM messages WHERE msg_id=? AND sender='other'", (ref,))
                if m:
                    quote, source = dec(m["text"]), f"{name} · {int(m['ts'][5:7])}월 {int(m['ts'][8:10])}일"
                    break
            ex = b.get("execution")
            if ex:
                listing = next((l for l in world["listings"] if l["id"] == ex["listing_id"]), {})
                ex = {**ex, "title": listing.get("title", ""), "date": listing.get("date", "")}
            sources = [self._card(s, people, dec) for s in b.get("sources", [])]
            links.update({c["url"]: c for c in sources if c["kind"] == "web"})
            ch = b.get("choices") or None
            if ch:
                ch = {"label": dec(ch["label"]), "selected": ch.get("selected") or "", "options": [
                    {"ref": o["ref"], "title": o["title"], "url": o["url"], "site": o["site"], "price": o.get("price") or 0,
                     "near": o.get("near") or o.get("area") or "", "snippet": o.get("snippet", "")} for o in ch["options"]]}
            versions = S.proposals.versions(p["proposal_id"])
            proposals.append({
                "id": p["proposal_id"], "person_app_id": APP_ROOMS.get(name, p["person_id"]), "person_name": name,
                "relation": (person.get("relation") or "").split(".")[0], "kind": p["kind"], "title": dec(p["title"]), "status": p["status"],
                "version": p["version"], "open": p["status"] in ("PROPOSED", "READY"), "summary": dec(b.get("summary", "")),
                "plan": [dec(x) for x in b.get("plan", [])], "rationale": dec(b.get("rationale", "")),
                "quote": quote, "quote_source": source, "sources": sources, "cost": b.get("cost_estimate_krw") or 0, "execution": ex,
                "choices": ch, "ask_them": [dec(x) for x in b.get("ask_them") or []],
                "change": dec(versions[-1]["change_summary"] or "") if versions else ""})
        approvals = []
        for a in S.db.all("SELECT * FROM approvals WHERE status='PENDING' ORDER BY created_at"):
            t = ((J(a["actions"]) or [{}])[0]).get("target") or {}
            approvals.append({"id": a["approval_id"], "session_id": a["session_id"], "title": t.get("title", ""), "date": t.get("date", ""),
                              "option": t.get("option", ""), "quantity": t.get("quantity", 0), "total": t.get("total", 0)})
        return {
            "loaded": True, "busy": bool(self.busy), "now": iso(r.clock.now()), "proposals": proposals, "approvals": approvals,
            "chat": [{"id": c["id"], "session_id": c["session_id"], "role": c["role"], "text": dec(c["text"]),
                      "links": [links[u] for u in dict.fromkeys(URL.findall(c["text"])) if u in links],
                      "sources": [self._card(s, people, dec) for s in json.loads(c["sources"] or "[]")]}
                     for c in S.db.all("SELECT * FROM chat_messages ORDER BY id")],
            "browser": self._browsing(S),
            "progress": {sid: steps for sid, steps in PROGRESS.items() if steps},
            # 쓰이고 있는 답. 끝이 가명 ID 의 중간이면 그 조각은 다음 번에 보낸다
            "stream": {sid: dec(re.sub(r"p_\w*$", "", text)) for sid, text in STREAM.items() if text},
            "user_name": S.prefs.get("user_name") or "",
            "notifications": [{"id": n["id"], "proposal_id": n["proposal_id"], "stage": n["stage"], "title": dec(n["title"]),
                               "body": dec(n["body"])} for n in S.db.all("SELECT * FROM notifications WHERE status='SENT' ORDER BY id")],
            "bookings": [{"id": b["booking_id"], "title": b["title"], "date": b.get("date") or "", "option": b["option"],
                          "quantity": b["quantity"], "total": b["total"]} for b in world["bookings"]],
            "calendar": [{"title": c["title"], "start": c["start"], "end": c["end"]} for c in world["calendar"] if c.get("by") == "mindy"],
        }

    def _card(self, s: dict, people: dict, dec) -> dict:
        """근거 하나를 앱이 그릴 카드로. 대화·통화·스토리·바깥 글·사용자가 알려 준 것."""
        base = self.r.S.cfg.web.base_url
        name = people.get(s.get("person_id"), {}).get("display_name", "")
        nim = name if is_title(name) else f"{name} 님"
        if s["kind"] == "conversation":
            who = "내가" if s["sender"] == "self" else nim + ("이" if (ord(nim[-1]) - 0xAC00) % 28 else "가")
            return {"kind": "conversation", "label": f"{who} {s['when']}에 한 말", "title": dec(s["text"]), "url": ""}
        if s["kind"] == "call":
            return {"kind": "call", "label": f"{nim}{"과" if (ord(nim[-1]) - 0xAC00) % 28 else "와"}의 통화 기록 · {s['when']}", "title": dec(s["text"]), "url": ""}
        if s["kind"] == "story":
            return {"kind": "story", "label": f"{nim}의 스토리 · {s['when']}", "title": dec(s["text"]), "url": "",
                    "image": f"{base}/web/story/{s['image']}" if s.get("image") else ""}
        if s["kind"] == "web":
            note = " · ".join(x for x in ("공식" if s.get("official") else "", f"{s['checked']} 확인") if x)
            return {"kind": "web", "label": note, "site": s["label"], "title": s["title"], "url": s["url"], "snippet": s.get("snippet", "")}
        return {"kind": "user", "label": f"{s['when']}에 직접 알려 주신 내용", "title": "", "url": ""}

    def _browsing(self, S) -> dict:
        """세션 → 에이전트가 열어 둔 예매 화면. 실행이 시작된 뒤부터, 사용자가 같은 화면을 지켜볼 수 있게 한다."""
        out = {}
        for row in S.db.all("SELECT session_id, detail FROM executions WHERE step='open_booking' AND session_id IS NOT NULL ORDER BY id"):
            lid = json.loads(row["detail"]).get("listing_id")
            done = bool(S.db.one("SELECT 1 FROM executions WHERE session_id=? AND step='confirm_booking' AND status='CONFIRMED'", (row["session_id"],)))
            out[row["session_id"]] = {"url": f"{S.cfg.web.base_url}/web/livestage/{lid}/booking", "done": done}
        return out

    # ---- iOS MockTalk 앱이 기대하는 형식 (mockapps 의 /control/state 와 같다)
    def talk_state(self) -> dict:
        rooms: dict[str, list] = {}
        stories: dict[str, list] = {}
        if self.r:
            S = self.r.S
            ids = {p["person_id"]: APP_ROOMS.get(p["display_name"], p["person_id"]) for p in S.people.list()}
            for m in S.db.all("SELECT * FROM messages WHERE kind='message' ORDER BY ts, seq"):
                room = ids.get(m["person_id"], m["person_id"])
                rooms.setdefault(room, []).append({
                    "id": m["msg_id"], "author": "me" if m["sender"] == "self" else room, "text": S.privacy.decode(m["text"]),
                    "sent_at": m["ts"][:19] + m["ts"][-6:], "seen": m["ts"] <= self.read_at.get(room, "")})
            base = S.cfg.web.base_url
            for i, post in enumerate(S.inbox.message_sources["stories"].posts()):
                raw = post["raw"]
                pid = S.privacy.resolve_room(raw.room)
                room = ids.get(pid, raw.room)
                stories.setdefault(room, []).append({
                    "id": raw.external_id or f"story_{i}", "author": room, "text": raw.text, "sent_at": iso(raw.ts)[:19] + iso(raw.ts)[-6:],
                    "seen": post["seen"], "image": f"{base}/web/story/{raw.meta['image']}" if raw.meta.get("image") else ""})
        return {"channel": "kakao", "rooms": rooms, "stories": stories}


def serve(port: int) -> None:
    console = Console(port)
    loop = asyncio.new_event_loop()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:      # 조용히
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/api/state":
                try:
                    body = json.dumps(console.state(), ensure_ascii=False, default=str).encode()
                except Exception as e:          # noqa: BLE001  불러오는 중에는 저장소가 잠시 없을 수 있다
                    body = json.dumps({"busy": console.busy or "불러오는 중", "loaded": None, "transient": str(e)}).encode()
                self._send(200, body, "application/json; charset=utf-8")
            elif self.path == "/api/app":
                try:
                    body = json.dumps(console.app_state(), ensure_ascii=False, default=str).encode()
                except Exception:               # noqa: BLE001
                    traceback.print_exc()
                    body = b'{"loaded": false, "busy": true}'
                self._send(200, body, "application/json; charset=utf-8")
            elif self.path.startswith("/api/remote/"):      # 앱이 자기 앞으로 온 조작 명령을 받아 간다
                with console.remote_lock:
                    urls = console.remote.pop(self.path.rsplit("/", 1)[-1], [])
                self._send(200, json.dumps({"urls": urls}).encode(), "application/json")
            elif self.path == "/control/state":
                try:
                    body = json.dumps(console.talk_state(), ensure_ascii=False).encode()
                except Exception:               # noqa: BLE001
                    body = b'{"channel":"kakao","rooms":{},"stories":{}}'
                self._send(200, body, "application/json; charset=utf-8")
            elif self.path.startswith("/web/"):         # 가상의 바깥 웹. 정보원 항목의 주소가 여기로 온다
                try:
                    S = console.r.S
                    code, body, ctype = mockweb.render(self.path, S.world.load(), S.cfg.runtime.timezone,
                                                       S.cfg.root / S.cfg.stories.assets_dir)
                except Exception:               # noqa: BLE001
                    traceback.print_exc()
                    code, body, ctype = 503, "시나리오를 먼저 불러오세요.".encode(), "text/plain; charset=utf-8"
                self._send(code, body, ctype)
            elif self.path in ("/", "/index.html"):
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self._send(404, b"not found", "text/plain")
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
            if self.path == "/api/remote":
                with console.remote_lock:
                    console.remote.setdefault(data["app"], []).append(data["url"])
                return self._send(200, b'{"ok":true}', "application/json")
            if self.path == "/control/read":            # MockTalk: 대화방을 열어 읽음
                if console.r:
                    console.read_at[data.get("person", "")] = iso(console.r.clock.now())
                return self._send(200, b'{"ok":true}', "application/json")
            if self.path == "/control/see_stories":     # MockGram: 그 사람의 스토리를 끝까지 봄
                room = console.room_of(data.get("person", "")) if console.r else None
                if room is None:
                    return self._send(200, b'{"ok":false}', "application/json")
                asyncio.run_coroutine_threadsafe(console.act("see_stories", room), loop)
                return self._send(200, b'{"ok":true}', "application/json")
            if self.path == "/control/message":         # MockTalk: 메시지를 보냄
                room = console.room_of(data.get("person", "")) if console.r else None
                if room is None:
                    return self._send(200, b'{"ok":false}', "application/json")
                data = {"kind": "say", "arg": {"room": room, "from": "me" if data.get("from") == "me" else "them", "text": data["text"]}}
            elif self.path != "/api/act":
                return self._send(404, b"not found", "text/plain")
            asyncio.run_coroutine_threadsafe(console.act(data["kind"], data.get("arg")), loop)
            self._send(200, b'{"ok":true}', "application/json")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)      # 이 컴퓨터에서만 열린다
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Mindy 검증 콘솔: http://127.0.0.1:{port}", flush=True)
    asyncio.set_event_loop(loop)
    loop.create_task(console.autopilot())
    loop.run_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
