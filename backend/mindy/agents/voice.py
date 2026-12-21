"""사용자가 읽는 글에 대한 결정적 처리. 표기(날짜·금액)를 만들고, 규칙을 어긴 글을 가려내고, 근거 ID 를 출처로 푼다.

말투의 방향은 prompts/voice.md 가 정한다. 여기서는 모델이 놓쳐도 사용자에게 닿으면 안 되는 것만 규칙으로 막는다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from mindy.core.clock import parse_dt

_WD = "월화수목금토일"
_URL = re.compile(r"https?://\S+")
_PERSON = re.compile(r"\bp_[a-z0-9_]+")
_ID = re.compile(r"\b[a-z]{1,6}_[a-z0-9_]*[0-9a-z]{2,}\b")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?")
_CODE = re.compile(r"\b(?:[A-Z][a-z]+){2,}\b|\b[A-Z]{4,}(?:_[A-Z]+)*\b")
_WON = re.compile(r"(?<![\d,])\d{5,}\s*원")
_DAY = re.compile(r"(\d{1,2})월\s*(\d{1,2})일\s*\(?\s*([월화수목금토일])(?:요일|\))")
_INTERNAL = {"UserMessage", "MessagesReceived", "MemoryUpdated", "UpdateMemory", "WatchDue", "WatchHit", "CheckDue",
             "SilenceDetected", "ProposalCreated", "ProposalUpdated", "ProposalResolved", "UserDecision", "ProfileChanged",
             "NotificationRequested", "NotificationSent", "ApprovalRequested", "ExecutionCompleted", "ExecutionFailed",
             "PROPOSED", "READY", "RESOLVED", "CANCELLED", "COMPLETED", "NEEDS_REAPPROVAL", "STOPPED_BY_USER", "IGNORE"}


def kdate(value: str | datetime | None, tz: str = "Asia/Seoul") -> str:
    """'12월 26일 토요일 오후 7시'. 요일을 모델이 계산하지 않도록 도구 결과에 함께 넣는다."""
    if not value:
        return ""
    try:
        t = value if isinstance(value, datetime) else parse_dt(value, tz)
    except (ValueError, TypeError):
        return ""
    out = f"{t.month}월 {t.day}일 {_WD[t.weekday()]}요일"
    if isinstance(value, str) and len(value) <= 10:
        return out
    half, hour = ("오전", t.hour) if t.hour < 12 else ("오후", t.hour - 12)
    return f"{out} {half} {hour or 12}시" + (f" {t.minute}분" if t.minute else "")


def won(n: int) -> str:
    return f"{n:,}원"


def lint(texts: list[str], now: datetime) -> list[str]:
    """사용자가 읽을 글에서 고쳐야 할 것. 비어 있으면 통과."""
    text = _URL.sub(" ", "\n".join(t for t in texts if t))
    text = _PERSON.sub("", text)        # 사람 ID 는 보일 때 이름으로 바뀐다. 사용자 자신은 p_me
    out = []
    if "사용자" in text:
        out.append("'사용자'라는 말이 있습니다. 읽는 사람이 바로 그 사람입니다. 그 말을 빼고 직접 말하는 문장으로 고치세요(예: '사용자 일정에' → '캘린더에').")
    if ids := sorted(set(_ID.findall(text))):
        out.append(f"내부 ID 가 그대로 있습니다: {ids}. 사용자가 아는 말(누가 언제 한 말, 어느 출처)로 풀어 쓰세요.")
    if codes := sorted({c for c in _CODE.findall(text) if c in _INTERNAL}):
        out.append(f"내부 용어가 있습니다: {codes}. 일어난 일을 풀어서 말하세요.")
    if iso := sorted(set(_ISO.findall(text))):
        out.append(f"날짜가 기계 표기입니다: {iso}. '12월 26일 토요일 오후 7시'처럼 쓰세요. 요일은 도구가 준 표기를 옮기세요.")
    if raw := sorted(set(_WON.findall(text))):
        out.append(f"금액에 쉼표가 없습니다: {raw}. '143,000원'처럼 쓰세요.")
    for m, d, wd in _DAY.findall(text):
        real = _nearest(int(m), int(d), now)
        if real and _WD[real.weekday()] != wd:
            out.append(f"{m}월 {d}일은 {wd}요일이 아니라 {_WD[real.weekday()]}요일입니다.")
    return out


def too_long(fields: dict[str, tuple[str, int]]) -> list[str]:
    """{이름: (글, 한도)}. 주소는 세지 않는다."""
    out = []
    for name, (text, cap) in fields.items():
        n = len(_PERSON.sub("이름", _URL.sub("", text or "")).strip())      # 가명은 이름 길이로 센다
        if n > cap:
            out.append(f"{name} 이(가) 깁니다({n}자, 한도 {cap}자). 덜 중요한 것을 빼고 줄이세요. 근거의 원문과 주소는 출처로 따로 붙습니다.")
    return out


def _nearest(month: int, day: int, now: datetime) -> datetime | None:
    best = None
    for year in (now.year - 1, now.year, now.year + 1):
        try:
            c = now.replace(year=year, month=month, day=day)
        except ValueError:
            continue
        if now - timedelta(days=120) <= c <= now + timedelta(days=300) and (best is None or abs(c - now) < abs(best - now)):
            best = c
    return best


def resolve_refs(S, refs: list[str]) -> tuple[list[dict], list[str]]:
    """근거 ID 를 사용자에게 보일 출처로 푼다. (출처 목록, 어디에서도 찾지 못한 ID)"""
    now, sources, unknown, seen = S.clock.now(), [], [], set()
    for ref in refs:
        ref = ref.strip()
        if not ref or ref in seen:
            continue
        seen.add(ref)
        if ref == "user":       # 사용자가 Mindy 에게 직접 알려 준 사실
            sources.append({"kind": "user", "ref": ref, "when": kdate(now)})
            continue
        m = S.db.one("SELECT * FROM messages WHERE msg_id=?", (ref,))
        if m:
            kind = {"call": "call", "story": "story"}.get(m.get("kind") or "", "conversation")
            meta = json.loads(m.get("meta") or "{}")
            when = kdate(m["ts"][:10])
            if meta.get("time_precision") == "observed":
                when = f"수집일 {when} (발화 시각 미확인)"
            src = {"kind": kind, "ref": ref, "person_id": m["person_id"], "sender": m["sender"],
                   "at": m["ts"], "when": when, "text": m["text"]}
            if kind == "story":
                src["image"] = meta.get("image", "")
            sources.append(src)
            continue
        name, _, item_id = ref.rpartition(":")
        for src in ([S.sources[name]] if name in S.sources else S.sources.values()):
            item = src.fetch(item_id, now)
            if item:
                sources.append({"kind": "web", "ref": item.id, "source": src.name, "label": getattr(src, "label", src.name),
                                "title": item.title, "url": item.url, "official": item.official,
                                "snippet": item.snippet, "published": kdate(item.published_at), "checked": kdate(now)})
                break
        else:
            unknown.append(ref)
    return sources, unknown
