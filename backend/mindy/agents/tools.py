"""에이전트 도구. 이름 → 생성 함수의 등록부이며, 어느 에이전트가 무엇을 갖는지는 config/agents.toml 이 정한다.

쓰기 도구는 상태 변경과 이벤트 기록을 한 트랜잭션으로 커밋한다. 에이전트가 말로 "했다"고 하는 것은 아무 효력이 없다.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Any, Callable, Literal

from langchain.tools import ToolRuntime

from mindy.core.clock import iso, parse_dt
from mindy.services import Services
from mindy.stores.messages import render
from mindy.agents.voice import kdate, lint, resolve_refs, too_long, won
from mindy.stores.proposals import CLOSED, VersionConflict

TOOLS: dict[str, Callable[[Services], Callable]] = {}


def tool(fn: Callable[[Services], Callable]) -> Callable[[Services], Callable]:
    TOOLS[fn.__name__] = fn
    return fn


def _j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str, indent=1)


def _brief(p: dict) -> dict:
    return {"proposal_id": p["proposal_id"], "person_id": p["person_id"], "topic": p["topic"], "kind": p["kind"],
            "title": p["title"], "status": p["status"], "version": p["version"], "snoozed_until": p["snoozed_until"],
            "updated_at": p["updated_at"]}


# ───────────────────────── 읽기

@tool
def read_messages(S: Services):
    def read_messages(person_id: str, since: str = "", until: str = "", limit: int = 40) -> str:
        """그 사람과의 기록을 시간순으로 읽는다. 메신저 대화의 원문, 통화 기록(누가 걸었고 몇 분인지만 있고 내용은 없다),
        그 사람이 올린 스토리 중 사용자가 끝까지 본 것이 한 줄씩 섞여 나온다. 각 줄 앞의 [msg_...], [call_...], [story_...] 가 근거 ID 다.
        since/until 은 ISO 시각(예: 2026-12-11T14:00). 비우면 가장 최근 limit 개를 준다."""
        return render(S.messages.read(person_id, since=since or None, until=until or None, limit=limit))
    return read_messages


@tool
def list_people(S: Services):
    def list_people() -> str:
        """살피는 사람들의 명부. 관계, 연락 주기(일), 생일이 있다."""
        return _j([{k: p[k] for k in ("person_id", "relation", "cadence_days", "birthday", "note")} for p in S.people.list()])
    return list_people


def _contact_shape(S: Services, person_id: str) -> dict:
    """두 사람의 연락을 기록에서 센다. 유대의 세기를 이루는 것 가운데 셀 수 있는 것(얼마나 자주, 얼마나 오래, 누가 먼저)만 다룬다.
    모델이 어림하지 않고 이 값을 읽게 한다. Mindy 가 본 기록의 범위이지 두 사람 사이의 전부가 아니다."""
    rows = S.db.all("SELECT ts, sender, kind FROM messages WHERE person_id=? AND kind IN ('message','call') "
                    "AND COALESCE(json_extract(meta, '$.time_precision'), '') != 'observed' ORDER BY ts, seq", (person_id,))
    if not rows:
        return {"기록": "없음"}
    now, days = S.clock.now(), {}
    for r in rows:      # 그날 처음 말을 건 쪽
        days.setdefault(r["ts"][:10], r["sender"])
    recent = [d for d in days if (now.date() - datetime.fromisoformat(d).date()).days <= 30]
    mine = sum(1 for v in days.values() if v == "self")
    return {"본_기록의_범위": f"{rows[0]['ts'][:10]} 부터 {len(days)}일치, {len(rows)}건",
            "최근_30일에_연락한_날": len(recent), "통화": sum(r["kind"] == "call" for r in rows),
            "그날_먼저_연락한_쪽": {"사용자": mine, "상대": len(days) - mine},
            "안내": "기록이 며칠치뿐이면 평소의 모습이라고 보지 않는다."}


@tool
def get_person(S: Services):
    def get_person(person_id: str) -> str:
        """한 사람의 명부 정보와 마지막 대화 시각."""
        if person_id == S.privacy.ME:
            return _j({"person_id": person_id, "relation": "사용자 본인", "문서": "/memory/me.md"})
        p = S.people.get(person_id)
        if not p:
            return f"명부에 없는 사람입니다: {person_id}"
        last = S.messages.last(person_id)
        return _j({**{k: p[k] for k in ("person_id", "relation", "cadence_days", "birthday", "note")},
                   "last_contact_at": last["ts"] if last else None, "last_contact_kind": last["kind"] if last else None,
                   "연락의_모양": _contact_shape(S, person_id)})
    return get_person


@tool
def get_preferences(S: Services):
    def get_preferences() -> str:
        """사용자의 목표, 예산, 알림 선호 등. 제안은 이 범위 안에서 만든다."""
        return _j({k: v for k, v in S.prefs.all().items() if k != "user_name"})      # 이름은 가명(p_me)으로만 다룬다
    return get_preferences


@tool
def set_preference(S: Services):
    def set_preference(key: str, value_json: str) -> str:
        """사용자가 자신의 선호를 분명히 말했을 때만 고친다. value_json 은 JSON 값(예: 150000, "저녁에만")."""
        value = json.loads(value_json)
        if key in S.prefs.all() and S.prefs.get(key) == value:
            return f"이미 저장된 선호입니다: {key}"
        # A changed user preference is also a memory change. Use the existing
        # memory -> proposal event flow so related proposals are reconsidered.
        with S.db.tx():
            S.prefs.set(key, value)
            statement = S.privacy.encode(f"사용자가 직접 알려 준 기준: {key} = {json.dumps(value, ensure_ascii=False)}")
            S.bus.publish("UpdateMemory", source="chat", subject="p_me", payload={
                "person_id": "p_me", "statement": statement, "origin": "user_preference"})
        return f"저장했습니다: {key}"
    return set_preference


@tool
def get_calendar(S: Services):
    def get_calendar(start: str, end: str) -> str:
        """사용자 캘린더의 일정. 상대방의 일정은 알 수 없다."""
        if not getattr(S.calendar, "available", True):
            return _j({"available": False, "reason": "캘린더가 연결되지 않아 일정을 확인할 수 없습니다."})
        tz = S.cfg.runtime.timezone
        return _j([{**e, "표기": kdate(e["start"], tz)} for e in S.calendar.events(parse_dt(start, tz), parse_dt(end, tz))])
    return get_calendar


@tool
def list_proposals(S: Services):
    def list_proposals(person_id: str = "", include_closed: bool = False) -> str:
        """제안 목록. 새로 만들기 전에 같은 목적의 제안이 이미 있는지, 거절된 적이 있는지 확인한다."""
        if person_id == "p_me":      # 사용자 자신은 모든 제안의 당사자다
            person_id = ""
        return _j([_brief(p) for p in S.proposals.list(person_id=person_id or None, include_closed=include_closed)])
    return list_proposals


@tool
def get_proposal(S: Services):
    def get_proposal(proposal_id: str) -> str:
        """제안 하나의 전체 내용, 버전 이력, 사용자의 결정 이력."""
        p = S.proposals.get(proposal_id)
        return _j({**p, "versions": S.proposals.versions(proposal_id)}) if p else f"없는 제안입니다: {proposal_id}"
    return get_proposal


@tool
def list_watches(S: Services):
    def list_watches(person_id: str = "") -> str:
        """지금 돌고 있는 외부 감시 목표."""
        return _j([{k: w[k] for k in ("watch_id", "person_id", "topic", "objective", "interval_hours", "next_run_at", "proposal_id")}
                   for w in S.watches.active(person_id or None)])
    return list_watches


@tool
def list_checks(S: Services):
    def list_checks(person_id: str = "") -> str:
        """예약해 둔 미래의 재평가."""
        return _j(S.checks.list(person_id or None))
    return list_checks


def _options(S: Services, item_ids: list[str]) -> tuple[list[dict], list[str]]:
    """고를 후보를 정보원에서 읽어 카드에 보일 값으로 만든다. (후보, 찾지 못한 ID)"""
    now, options, missing = S.clock.now(), [], []
    for raw in dict.fromkeys(i.strip() for i in item_ids if i.strip()):
        name, _, item_id = raw.rpartition(":")
        for src in ([S.sources[name]] if name in S.sources else S.sources.values()):
            if (item := src.fetch(item_id, now)) is not None:
                options.append({"ref": item.id, "source": src.name, "site": getattr(src, "label", src.name), "title": item.title,
                                "url": item.url, "price": item.extra.get("price"), "price_표기": won(item.extra["price"]) if item.extra.get("price") else "",
                                "area": item.extra.get("area") or "", "near": item.extra.get("near") or "", "snippet": item.snippet})
                break
        else:
            missing.append(raw)
    return options, missing


CITES: dict[str, list[dict]] = {}      # 세션 → 이번 답에 붙일 근거. 답이 저장될 때 함께 저장되고 비워진다


@tool
def cite(S: Services):
    def cite(refs: list[str], runtime: ToolRuntime = None) -> str:
        """답의 근거를 화면에 근거 카드로 붙인다. 근거를 대며 답할 때는 답을 쓰기 전에 이 도구를 부른다.
        refs 에는 기록의 ID([msg_...], [call_...], [story_...]), 정보원 항목의 item_id, 제안의 sources 에 있는 ref 를 넣는다.
        사용자가 직접 알려 준 사실이면 "user". 카드에 원문·사진·주소가 그대로 보이므로 답의 글에는 그것을 옮겨 적지 않는다."""
        sources, unknown = resolve_refs(S, refs)
        sid = runtime.context.session_id
        if sid and sources:
            have = {s["ref"] for s in CITES.setdefault(sid, [])}
            CITES[sid] += [s for s in sources if s["ref"] not in have]
        return _j({"붙인_근거": [{k: s.get(k) for k in ("kind", "ref", "when", "label", "title", "text") if s.get(k)} for s in sources],
                   **({"찾지_못한_값": unknown} if unknown else {})})
    return cite


# ───────────────────────── Proposal & Decision 의 쓰기

@tool
def upsert_proposal(S: Services):
    def upsert_proposal(
        person_id: str, topic: str, kind: Literal["contact", "plan", "gift"], title: str, summary: str,
        plan: list[str], rationale: str, evidence_refs: list[str],
        status: Literal["PROPOSED", "READY"] = "PROPOSED", proposal_id: str = "", base_version: int = 0,
        change_summary: str = "", cost_estimate_krw: int = 0,
        listing_id: str = "", option: str = "", quantity: int = 0,
        ask_them: list[str] = [], choice_label: str = "", choice_item_ids: list[str] = [],
        notify_stage: Literal["none", "new", "ready", "deadline"] = "none", notify_reason: str = "",
        runtime: ToolRuntime = None,
    ) -> str:
        """제안을 만들거나(proposal_id 를 비움) 고친다(proposal_id 와 읽었던 base_version 을 줌).
        kind: contact=사용자가 직접 연락, plan=함께할 계획·예약, gift=선물.
        status: PROPOSED=제안 단계, READY=두 사람의 합의가 확인되어 사용자가 승인하면 실행할 수 있음.
        예약이 필요한 계획이면 listing_id, option, quantity 를 채운다. 승인은 이 값에 묶인다. 이 값을 주면 도구가
        예약처에서 가격과 남은 수량을 직접 확인해 돌려주므로, 따로 확인을 미룰 필요가 없다.
        evidence_refs 에는 근거 메시지 ID 와 정보원 항목 ID 를 넣는다. cost_estimate_krw 는 계획 전체의 예상 비용이다
        (예약 금액 포함). 내용을 고치면 이 값도 다시 계산한다.
        notify_stage: 이 변경을 사용자에게 알릴 가치가 있으면 단계를 준다(new=새 제안, ready=승인할 수 있게 됨,
        deadline=마감 임박). 조용히 고치기만 할 때는 none. 실제로 보낼지는 알림 처리기가 정한다.
        title, summary, plan, rationale, change_summary 는 사용자가 그대로 읽는 글이다. 말투 지침대로 쓴다.
        evidence_refs 의 항목은 도구가 출처(누가 언제 한 말, 어느 정보원의 어느 글과 주소)로 풀어 카드에 붙인다.
        사용자가 Mindy 에게 직접 알려 준 사실이 근거면 "user" 를 넣는다.
        ask_them: 상대의 뜻을 들어야 정할 수 있어 아직 비워 둔 것(한 줄씩, 세 개 이내). 사용자가 상대와 이야기해 볼 거리로
        카드에 보인다. 호출할 때마다 지금 남아 있는 것만 다시 적는다. 대화에서 정해진 것은 뺀다.
        choice_label, choice_item_ids: 사용자가 여럿 중 하나를 고를 것(식당, 선물 등)이 있으면 무엇을 고르는지(choice_label)와
        정보원에서 확인한 후보의 item_id 둘에서 네 개를 넣는다. 도구가 이름·가격·위치·주소를 채워 고르는 화면으로 붙인다.
        비워 두면 앞 버전의 후보와 사용자가 고른 것이 그대로 남는다. 사용자가 골랐다고 해서 후보를 지우지 않는다.
        후보 자체가 필요 없어졌을 때만 choice_item_ids=["none"]."""
        v = S.cfg.voice_limits
        problems = lint([title, summary, *plan, rationale, change_summary, *ask_them, choice_label], S.clock.now()) + too_long({
            "title": (title, v.title), "summary": (summary, v.summary), "rationale": (rationale, v.rationale),
            "change_summary": (change_summary, v.change), **{f"plan[{i}]": (x, v.plan_step) for i, x in enumerate(plan)},
            **{f"ask_them[{i}]": (x, v.plan_step) for i, x in enumerate(ask_them)}, "choice_label": (choice_label, v.title)})
        if len(ask_them) > v.plan_steps:
            problems.append(f"ask_them 이 {len(ask_them)}개입니다. {v.plan_steps}개 이내로 줄이세요.")
        if len(plan) > v.plan_steps:
            problems.append(f"plan 이 {len(plan)}단계입니다. {v.plan_steps}단계 이내로 줄이세요.")
        if problems:
            return "거부됨: 사용자가 읽는 글을 고쳐서 다시 호출하세요.\n- " + "\n- ".join(problems)
        if status == "READY" and ask_them:      # 준비됐다는 말과 아직 물어볼 것이 있다는 말은 함께 서지 못한다
            return ("거부됨: READY 는 상대와 정할 것이 남지 않았다는 뜻인데 ask_them 이 남아 있습니다. 기록에 이미 근거가 있는 것"
                    "(상대가 말한 취향, 대화에서 정해진 것, 사용자가 스스로 정하겠다고 한 것)은 ask_them 에서 빼고 READY 로 다시 호출하세요. "
                    "상대의 답 없이는 실행할 수 없는 것이 정말 남았을 때만 PROPOSED 로 둡니다.")
        body = {"summary": summary, "plan": plan, "rationale": rationale, "evidence_refs": evidence_refs,
                "cost_estimate_krw": cost_estimate_krw, "ask_them": ask_them}
        checked: dict = {}
        prev_body = (S.proposals.get(proposal_id) or {}).get("body", {}) if proposal_id else {}
        prev = prev_body.get("execution")
        if choice_item_ids == ["none"] and (prev_body.get("choices") or {}).get("selected"):
            checked["후보_유지"] = "사용자가 이미 하나를 고른 후보라 지우지 않고 그대로 두었습니다."      # 사용자의 선택은 에이전트가 지우지 못한다
        elif choice_item_ids == ["none"]:
            # 사용자에게 보여 준 후보는 조건이 바뀌었다고 사라지지 않고 바뀌어야 한다. 한 번은 되묻는다
            asked = S.__dict__.setdefault("_drop_asked", set())
            key = (proposal_id, (S.proposals.get(proposal_id) or {}).get("version"))
            if prev_body.get("choices") and key not in asked:
                asked.add(key)
                return ("거부됨: 이 제안에는 사용자에게 보여 준 후보가 있습니다. 조건(취향, 피해야 할 것, 예산, 위치)이 바뀐 것이면 후보를 없애지 말고, "
                        "researcher 나 search_source 로 새 조건에 맞는 후보를 찾아 choice_item_ids 에 바꿔 넣으세요. "
                        "고를 일 자체가 계획에서 빠졌거나 찾아봐도 맞는 후보가 둘이 안 될 때만 [\"none\"] 으로 다시 호출하고, change_summary 에 그 까닭을 적습니다.")
            body["choices"] = None
        elif choice_item_ids:      # 후보는 정보원에 실제로 있는 것만 받고, 보일 값은 정보원에서 읽는다
            options, missing = _options(S, choice_item_ids)
            if missing or len(options) < 2:
                return (f"거부됨: 고를 후보는 정보원에서 확인한 항목 둘 이상이어야 합니다(확인된 것 {len(options)}개, 찾지 못한 값 {missing}). "
                        "후보가 줄었으면 지우지 말고 채웁니다. researcher 나 search_source 로 같은 조건(취향, 위치, 예산, 피해야 할 것)에 맞는 "
                        "다른 후보를 더 찾아 item_id 를 그대로 넣어 다시 호출하세요. 이 거부는 형식에 관한 것이며, 제안을 그만둘 이유는 아닙니다.")
            old = prev_body.get("choices") or {}
            body["choices"] = {"label": choice_label or old.get("label") or "후보", "options": options,
                               "selected": old.get("selected") if old.get("selected") in [o["ref"] for o in options] else None}
            checked["후보_확인"] = [{k: o[k] for k in ("ref", "title", "price", "near")} for o in options]
        if prev and not listing_id:      # 승인이 묶이는 값이 수정 중에 말없이 사라지지 않게 한다
            opts = list((S.booking.describe(prev["listing_id"]) or {}).get("prices", {}))
            return (f"거부됨: 이 제안에는 실행 대상이 있습니다 {_j(prev)}. 유지하거나 바꾸려면 listing_id, option, quantity 를 함께 주세요"
                    f"(가능한 option: {opts}). 가격과 남은 수량은 이 도구가 확인합니다. 예약을 계획에서 빼려면 listing_id=\"none\".")
        if listing_id == "none":
            listing_id = ""
        if listing_id:     # 승인이 묶이는 값이므로 예약처에 실제로 있는 것만 받는다
            listing = S.booking.describe(listing_id)
            if listing is None:
                return f"거부됨: 예약처에 없는 항목입니다: {listing_id}. 정보원에서 확인한 item_id 를 그대로 쓰세요."
            if option not in listing["prices"]:
                return f"거부됨: option 은 예약처의 표기 그대로 {list(listing['prices'])} 중 하나여야 합니다."
            if quantity < 1:
                return "거부됨: quantity 는 1 이상이어야 합니다."
            # 사용자가 읽는 글과 승인이 묶이는 값이 서로 다른 것을 가리키면 안 된다
            said = [o for o in listing["prices"] if o in " ".join([title, summary, *plan, change_summary])]
            if said and option not in said:
                return (f"거부됨: 글에는 {said} 라고 적었는데 실행 대상의 option 은 '{option}' 입니다. 사용자가 승인하는 것은 실행 대상입니다. "
                        "기록에서 정해진 쪽으로 글과 option 을 맞춰 다시 호출하세요.")
            unit, left = listing["prices"][option], listing.get("stock", {}).get(option, 0)
            # 금액은 에이전트가 적은 값이 아니라 예약처에서 읽은 값을 남긴다. 실행할 때 이 값과 대조한다
            body["execution"] = {"listing_id": listing_id, "option": option, "quantity": quantity,
                                 "unit_price": unit, "total": unit * quantity}
            body["cost_estimate_krw"] = max(cost_estimate_krw, unit * quantity)
            checked = {"예약처_확인": {"항목": listing["title"], "날짜": listing.get("date"),
                                   "날짜_표기": kdate(listing.get("date"), S.cfg.runtime.timezone), "option": option, "단가": unit,
                                   "합계": unit * quantity, "합계_표기": won(unit * quantity), "남은_수량": left,
                                   "예약_가능": left >= quantity, "확인한_때": kdate(S.clock.now())}}
            if left < quantity:
                status = "PROPOSED"      # 지금 예약할 수 없는 것을 승인 단계로 올리지 않는다
        # 근거 ID 를 사용자가 확인할 수 있는 출처로 풀어 둔다. 실행 대상은 근거에 없어도 출처에 넣는다
        body["sources"], unknown = resolve_refs(S, [*evidence_refs, *([listing_id] if listing_id else [])])
        if unknown:
            checked["확인되지_않은_근거"] = {"ids": unknown, "안내": "대화나 정보원에서 찾을 수 없어 출처에 넣지 않았습니다. "
                                      "read_messages 의 [msg_...] 나 정보원의 item_id 를 그대로 쓰세요."}
        if not body["sources"]:
            return ("거부됨: 근거가 하나도 확인되지 않습니다. evidence_refs 에 대화의 메시지 ID 나 정보원의 item_id 를, 사용자가 직접 알려 준 사실이면 \"user\" 를 넣으세요. "
                    f"찾지 못한 값: {unknown}")
        if not proposal_id and kind == "contact":      # 근거로 든 기록 뒤에 사용자가 이미 연락했다면 한 번 되묻는다
            at = max((x["at"] for x in body["sources"] if x.get("person_id") == person_id and x.get("at")), default=None)
            later = at and S.db.all("SELECT * FROM messages WHERE person_id=? AND sender='self' AND kind IN ('message','call') AND ts>? "
                                    "ORDER BY ts", (person_id, at))
            asked = S.__dict__.setdefault("_contact_asked", set())
            if later and (person_id, later[-1]["msg_id"]) not in asked:
                asked.add((person_id, later[-1]["msg_id"]))
                return ("거부됨(확인 필요): 근거로 든 기록 뒤에 사용자가 이 사람에게 이미 연락한 기록이 있습니다.\n" + render(later[-5:]) +
                        "\n이 연락으로 제안하려던 일이 이미 챙겨졌다면 제안을 만들지 않습니다. 기간을 좁혀 읽어 놓친 기록일 수 있으니 "
                        "근거가 된 때부터 지금까지를 봅니다. 그래도 따로 권할 일이 남았다면 같은 내용으로 다시 호출하면 저장됩니다.")
        src = runtime.context.agent
        try:
            if proposal_id:
                p = S.proposals.update(proposal_id, base_version=base_version, source=src, title=title, status=status,
                                       body=body, change_summary=change_summary)
            else:
                if S.people.get(person_id) is None:
                    return f"명부에 없는 사람입니다: {person_id}"
                p = S.proposals.create(person_id=person_id, topic=topic, kind=kind, title=title, status=status, body=body, source=src)
        except (VersionConflict, KeyError) as e:
            return f"거부됨: {e}"
        out = {"proposal_id": p["proposal_id"], "version": p["version"], "status": p["status"], **checked}
        if p["status"] == "PROPOSED" and checked.get("예약처_확인", {}).get("예약_가능"):
            out["안내"] = ("실행 대상은 방금 예약처에서 확인됐고 지금 예약할 수 있습니다. 두 사람의 합의가 대화에서 확인된 상태라면 "
                         "같은 내용으로 status=READY, notify_stage=ready 로 올리세요. 합의가 아직이면 그대로 둡니다.")
        if not listing_id and kind == "plan":      # 근거로 든 항목이 예약할 수 있는 것인데 실행 대상이 비어 있다
            able = {s["ref"]: list((S.booking.describe(s["ref"]) or {}).get("prices", {}))
                    for s in body["sources"] if s["kind"] == "web" and S.booking.describe(s["ref"]) is not None}
            if able:
                out["안내"] = (f"근거로 든 항목은 Mindy 가 예약까지 맡을 수 있는 대상입니다(listing_id → 가능한 option: {able}). "
                             "실행 대상이 비어 있으면 사용자는 예약을 맡길 수 없습니다. 예약이 이 계획의 일부라면 같은 내용에 "
                             "listing_id, option, quantity 를 채워 다시 호출하세요. 가격과 남은 수량은 이 도구가 확인합니다.")
        if kind == "gift" and not p["body"].get("choices") and "안내" not in out:
            out["안내"] = ("선물 제안인데 고를 후보가 없습니다. 무엇을 살지 찾는 수고가 그대로 남습니다. 그 사람의 관심사와 예산에 맞는 "
                         "후보를 researcher 로 찾아 같은 내용에 choice_label, choice_item_ids 를 채워 다시 호출하세요. "
                         "관심사에 대한 근거가 전혀 없어 후보를 낼 수 없는 경우에만 그대로 둡니다.")
        if notify_stage != "none":
            S.notifications.request(proposal_id=p["proposal_id"], stage=notify_stage, urgency="normal", title=title,
                                    body=summary, reason=notify_reason)
            out["notification"] = "요청함. 발송 여부는 알림 정책이 정한다."
        return _j(out)
    return upsert_proposal


@tool
def resolve_proposal(S: Services):
    def resolve_proposal(proposal_id: str, outcome: Literal["RESOLVED", "CANCELLED", "COMPLETED"], reason: str,
                         runtime: ToolRuntime = None) -> str:
        """제안을 끝낸다. RESOLVED=사용자가 직접 행동한 것이 확인됨, CANCELLED=더 이상 타당하지 않음,
        COMPLETED=Mindy 가 맡은 예약 실행이 끝남(영수증이 있을 때만)."""
        if outcome == "COMPLETED" and not S.db.one(
                "SELECT 1 FROM executions WHERE proposal_id=? AND step='confirm_booking' AND status='CONFIRMED'", (proposal_id,)):
            return "거부됨: COMPLETED 는 확정된 예약이 있을 때만 씁니다. 사용자가 직접 한 일이면 RESOLVED 로 끝내세요."
        try:
            p = S.proposals.close(proposal_id, outcome=outcome, reason=reason, source=runtime.context.agent)
        except KeyError:
            return f"없는 제안입니다: {proposal_id}"
        out = _brief(p)
        related = [{"watch_id": w["watch_id"], "topic": w["topic"], "objective": w["objective"]} for w in S.watches.active()
                   if w["proposal_id"] == proposal_id or (w["person_id"] == p["person_id"] and w["topic"] == p["topic"])]
        if related:     # 딸린 감시를 남길지는 끝낸 이유에 달려 있으므로 판단은 에이전트에게 둔다
            out["아직_켜져_있는_감시"] = related
            out["안내"] = "이 제안과 같은 주제의 감시입니다. 더 지켜볼 이유가 없으면 cancel_watch 로 끄세요."
        return _j(out)
    return resolve_proposal


@tool
def register_watch(S: Services):
    def register_watch(topic: str, objective: str, queries: list[str], person_id: str = "", sources: list[str] = [],
                       interval_hours: float = 0, proposal_id: str = "") -> str:
        """아직 세상에 없는 정보를 기다려야 할 때, 외부 감시를 Web Monitoring 에 맡긴다.
        objective 와 queries 에는 공개 정보만 쓴다(찾는 대상의 이름, 지역, 종류). 사람에 대한 내용은 넣지 않는다.
        sources 를 비우면 Web Monitoring 이 정보원을 고른다. interval_hours 를 0 으로 두면 기본 주기를 쓴다."""
        text = " ".join([topic, objective, *queries])
        for p in S.people.list():
            if any(n and n in text for n in (p["person_id"], p["display_name"], *p["aliases"])):
                return "거부됨: 감시 목표에 사람을 가리키는 표현이 있습니다. 공개 정보만으로 다시 쓰세요."
        unknown = [s for s in sources if s not in S.sources]
        if unknown:
            return f"거부됨: 없는 정보원 {unknown}. 가능한 값: {list(S.sources)}"
        try:
            w, created = S.watches.register(person_id=person_id or None, topic=topic, objective=objective, sources=sources,
                                            queries=queries, interval_hours=interval_hours or None, proposal_id=proposal_id or None)
        except ValueError as e:
            return f"거부됨: {e}"
        return _j({"watch_id": w["watch_id"], "created": created, "interval_hours": w["interval_hours"]})
    return register_watch


@tool
def cancel_watch(S: Services):
    def cancel_watch(watch_id: str, reason: str) -> str:
        """감시를 끝낸다. 목적이 달성됐거나 관심이 사라졌을 때."""
        return "끝냈습니다." if S.watches.cancel(watch_id, reason) else f"활성 Watch 가 아닙니다: {watch_id}"
    return cancel_watch


@tool
def schedule_check(S: Services):
    def schedule_check(objective: str, due_at: str, person_id: str = "", topic: str = "", proposal_id: str = "") -> str:
        """지금은 할 일이 없지만 나중에 다시 봐야 할 때, 그 시각에 자신을 깨우도록 예약한다.
        due_at 은 ISO 시각. objective 에는 그때 무엇을 확인할지 적는다. objective 안의 때는 "내일" 같은 말이 아니라
        날짜와 시각으로 적는다. 이 글은 그 시각에 다시 읽힌다."""
        due = parse_dt(due_at, S.cfg.runtime.timezone)
        if due <= S.clock.now():
            return f"거부됨: 지난 시각입니다. 지금은 {iso(S.clock.now())}"
        c, created = S.checks.schedule(person_id=person_id or None, topic=topic or None, objective=objective, due_at=due,
                                       proposal_id=proposal_id or None)
        return _j({"check_id": c["check_id"], "created": created, "due_at": c["due_at"],
                   "때_표기": kdate(c["due_at"], S.cfg.runtime.timezone)})
    return schedule_check


@tool
def request_notification(S: Services):
    def request_notification(proposal_id: str, stage: Literal["new", "ready", "deadline", "result"], title: str, body: str,
                             reason: str, urgency: Literal["normal", "high"] = "normal") -> str:
        """제안의 내용은 그대로인데 알릴 일만 생겼을 때 쓴다(예: 마감 임박). 제안을 만들거나 고치면서 알릴 때는
        upsert_proposal 의 notify_stage 를 쓴다. 실제로 보낼지는 알림 처리기가 정한다.
        stage: new=새 제안, ready=승인할 수 있게 됨, deadline=마감 임박, result=실행 결과."""
        if S.proposals.get(proposal_id) is None:
            return f"없는 제안입니다: {proposal_id}"
        if problems := lint([title, body], S.clock.now()):
            return "거부됨: 사용자가 읽는 글을 고쳐서 다시 호출하세요.\n- " + "\n- ".join(problems)
        try:
            nid = S.notifications.request(proposal_id=proposal_id, stage=stage, urgency=urgency, title=title, body=body, reason=reason)
        except ValueError as e:
            return f"거부됨: {e}"
        return f"요청했습니다 (notification {nid}). 발송 여부는 알림 정책이 정합니다."
    return request_notification


# ───────────────────────── 정보원 (Web Monitoring, researcher)

def _item_brief(i) -> dict:
    return {"source": i.source, "item_id": i.id, "title": i.title, "url": i.url, "published_at": i.published_at,
            "게시일_표기": kdate(i.published_at), "official": i.official, "snippet": i.snippet}


@tool
def list_sources(S: Services):
    def list_sources() -> str:
        """쓸 수 있는 정보원과 성격."""
        return _j([{"source": s.name, "kind": s.kind, "description": s.description} for s in S.sources.values()])
    return list_sources


@tool
def search_source(S: Services):
    def search_source(source: str, query: str) -> str:
        """정보원 하나를 검색한다. 결과의 item_id 로 fetch_item 을 불러 원문을 확인한다."""
        if source not in S.sources:
            return f"없는 정보원입니다. 가능한 값: {list(S.sources)}"
        return _j([_item_brief(i) for i in S.sources[source].search(query, S.clock.now())]) or "[]"
    return search_source


@tool
def fetch_item(S: Services):
    def fetch_item(source: str, item_id: str) -> str:
        """항목의 원문과 세부 정보(날짜, 장소, 가격, 잔여석 등)."""
        i = S.sources[source].fetch(item_id, S.clock.now()) if source in S.sources else None
        if i is None:
            return "찾을 수 없습니다."
        shown = {"날짜_표기": kdate(i.extra["date"], S.cfg.runtime.timezone)} if i.extra.get("date") else {}
        if (b := S.booking.describe(i.id)) is not None:      # Mindy 가 예약까지 맡을 수 있는 대상임을 알린다
            shown["예약_대상"] = {"listing_id": i.id, "option_표기": list(b.get("prices", {}))}
        return _j({**_item_brief(i), "body": i.body, **i.extra, **shown, "확인한_때": kdate(S.clock.now())})
    return fetch_item


@tool
def get_watch(S: Services):
    def get_watch(watch_id: str) -> str:
        """감시 목표, 지난 조회의 노트, 이미 보고한 항목."""
        w = S.watches.get(watch_id)
        if not w:
            return f"없는 Watch 입니다: {watch_id}"
        return _j({k: w[k] for k in ("watch_id", "topic", "objective", "queries", "sources", "notes", "known", "last_run_at", "status")})
    return get_watch


@tool
def update_watch_notes(S: Services):
    def update_watch_notes(watch_id: str, notes: str) -> str:
        """다음 조회 때의 자신에게 남기는 노트. 어디를 어떤 질의로 봤는지, 무엇을 이미 알고 무엇을 걸렀는지 적는다. 통째로 덮어쓴다."""
        S.watches.set_notes(watch_id, notes)
        return "저장했습니다."
    return update_watch_notes


@tool
def report_finding(S: Services):
    def report_finding(watch_id: str, source: str, item_id: str, summary: str, why_new: str, conditions: list[dict]) -> str:
        """감시 목표에 맞는 새 소식을 보고한다. 정보원에 실제로 있는 항목만 보고할 수 있다.
        conditions 에는 감시 목표에 적힌 조건(대상, 지역, 시기, 종류)을 하나씩 나눠 원문과 대조한 결과를 적는다.
        항목마다 {"condition": 목표의 조건, "found": 원문에 적힌 그대로, "ok": 맞으면 true}. 하나라도 맞지 않으면 보고되지 않는다."""
        if not conditions or any(not (c.get("condition") and c.get("found")) for c in conditions):
            return "거부됨: conditions 에 감시 목표의 조건을 하나씩, 원문에서 확인한 내용과 함께 적으세요."
        off = [c for c in conditions if not c.get("ok")]
        if off:
            return ("거부됨(보고하지 않음): 목표와 다른 조건이 있습니다 ("
                    + "; ".join(f"{c['condition']} ≠ {c['found']}" for c in off)
                    + "). 걸렀다는 것과 그 이유를 update_watch_notes 로 남기세요.")
        w = S.watches.get(watch_id)
        item = S.sources[source].fetch(item_id, S.clock.now()) if source in S.sources else None
        if not w or w["status"] != "ACTIVE":
            return f"활성 Watch 가 아닙니다: {watch_id}"
        if item is None:
            return "거부됨: 정보원에서 그 항목을 찾을 수 없습니다. search_source 결과의 item_id 를 그대로 쓰세요."
        if item.fingerprint in w["known"]:
            return "이미 보고한 항목입니다. 다시 보고하지 않습니다."
        with S.db.tx():
            S.watches.add_known(watch_id, [item.fingerprint])
            S.bus.publish("WatchHit", source="web_monitoring", subject=w["person_id"] or watch_id, payload={
                "watch_id": watch_id, "person_id": w["person_id"], "topic": w["topic"], "objective": w["objective"],
                "proposal_id": w["proposal_id"], "source": source, "item_id": item_id, "title": item.title, "url": item.url,
                "published_at": item.published_at, "official": item.official, "summary": summary, "why_new": why_new})
        return "보고했습니다."
    return report_finding


# ───────────────────────── Chat Supervisor 의 위임

def _delegate(S: Services, type_: str, subject: str, payload: dict, ctx) -> str:
    """Command 를 보내고, 그로 인한 일이 끝날 때까지 잠시 기다려 결과를 요약한다."""
    start_seq = S.db.one("SELECT COALESCE(MAX(seq),0) s FROM events")["s"]
    cmd = S.bus.publish(type_, source="chat", subject=subject, payload=payload, correlation_id=f"cmd_{ctx.run_id}_{start_seq}")
    deadline = time.monotonic() + S.cfg.chat.command_wait_seconds
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if S.bus.chain_done(cmd.correlation_id):
            break
    effects = [e for e in S.bus.log(start_seq) if e.correlation_id == cmd.correlation_id and e.event_id != cmd.event_id]
    done = S.bus.chain_done(cmd.correlation_id)
    lines = [f"- {e.type}: {json.dumps(e.payload, ensure_ascii=False)[:400]}" for e in effects]
    head = "처리가 끝났습니다." if done else "접수했고 아직 처리 중입니다. 결과는 세션에 이어서 표시됩니다."
    return head + ("\n일어난 변화:\n" + "\n".join(lines) if lines else "\n상태 변화는 없었습니다.")


@tool
def request_memory_update(S: Services):
    def request_memory_update(person_id: str, statement: str, runtime: ToolRuntime = None) -> str:
        """사용자가 사람이나 관계에 대한 사실을 알려 주거나 정정했을 때, Human Modeling 에게 기억 갱신을 맡긴다.
        statement 에는 사용자가 말한 사실을 그대로 옮긴다. 이 기억에 기대던 제안과 감시는 뒤이어 재평가된다."""
        return _delegate(S, "UpdateMemory", person_id, {"person_id": person_id, "statement": statement, "origin": "user_chat"},
                         runtime.context)
    return request_memory_update


@tool
def request_proposal_update(S: Services):
    def request_proposal_update(proposal_id: str, instruction: str, runtime: ToolRuntime = None) -> str:
        """사용자가 제안의 내용(날짜, 예산, 구성)을 바꿔 달라고 했을 때, Proposal & Decision 에게 맡긴다."""
        p = S.proposals.get(proposal_id)
        if not p:
            return f"없는 제안입니다: {proposal_id}"
        return _delegate(S, "UpdateProposal", p["person_id"], {"proposal_id": proposal_id, "instruction": instruction}, runtime.context)
    return request_proposal_update


@tool
def request_new_proposal(S: Services):
    def request_new_proposal(person_id: str, instruction: str, runtime: ToolRuntime = None) -> str:
        """사용자가 새 제안을 직접 요청했을 때, Proposal & Decision 에게 맡긴다."""
        return _delegate(S, "CreateProposal", person_id, {"person_id": person_id, "instruction": instruction}, runtime.context)
    return request_new_proposal


# ───────────────────────── executor: 승인된 실행

def _record(S: Services, session_id: str | None, proposal_id: str | None, step: str, status: str, detail: dict) -> None:
    S.db.run("INSERT INTO executions(session_id,proposal_id,step,status,detail,at) VALUES(?,?,?,?,?,?)",
             (session_id, proposal_id, step, status, json.dumps(detail, ensure_ascii=False), iso(S.clock.now())))


def _stopped(S: Services, session_id: str | None) -> bool:
    row = S.db.one("SELECT stop_requested FROM session_flags WHERE session_id=?", (session_id,))
    return bool(row and row["stop_requested"])


@tool
def open_booking(S: Services):
    def open_booking(listing_id: str, runtime: ToolRuntime = None) -> str:
        """예약처에서 그 항목의 예매 화면을 열어 날짜, 선택지별 가격과 남은 수량을 확인한다. 아무것도 바꾸지 않는다."""
        if not getattr(S.booking, "available", True):
            return "실제 예약 연동은 아직 지원하지 않습니다."
        e = S.booking.describe(listing_id)
        if e and runtime is not None and runtime.context is not None:      # 사용자가 같은 화면을 지켜볼 수 있게 남긴다
            _record(S, runtime.context.session_id, None, "open_booking", "OK", {"listing_id": listing_id})
        return _j({k: e.get(k) for k in ("id", "title", "date", "venue", "prices", "stock")}) if e else "찾을 수 없는 공고입니다."
    return open_booking


@tool
def select_option(S: Services):
    def select_option(listing_id: str, option: str, quantity: int, runtime: ToolRuntime = None) -> str:
        """선택지와 수량을 잡아 두고 금액을 받는다. 확정 전이므로 되돌릴 수 있다. 돌려받은 hold_id 로 confirm_booking 을 부른다."""
        ctx = runtime.context
        if _stopped(S, ctx.session_id):
            return "STOPPED_BY_USER: 사용자가 중지했습니다. 더 진행하지 마세요."
        try:
            hold = S.booking.hold(listing_id, option, quantity)
        except ValueError as e:
            return f"실패: {e}"
        _record(S, ctx.session_id, None, "select_option", "OK", hold)
        return _j({**hold, "다음": "잡아 두기만 한 상태입니다. 이 hold_id 로 confirm_booking 을 호출해야 사용자에게 승인 화면이 뜹니다. "
                                 "글로 승인을 묻고 끝내면 사용자는 승인할 수 없습니다."})
    return select_option


@tool
def confirm_booking(S: Services):
    def confirm_booking(hold_id: str, proposal_id: str, proposal_version: int, runtime: ToolRuntime = None) -> str:
        """예약을 확정한다. 되돌릴 수 없으며, 호출 직전에 사용자 승인을 받는다.
        proposal_version 에는 사용자가 진행을 요청했을 때의 제안 버전을 넣는다."""
        ctx = runtime.context
        with S.db.tx():
            # 같은 승인의 재시도는 영수증만 돌려주고 완료 이벤트와 알림을 반복하지 않는다.
            completed = S.db.all("SELECT detail FROM executions WHERE session_id=? AND proposal_id=? "
                                 "AND step='confirm_booking' AND status='CONFIRMED'", (ctx.session_id, proposal_id))
            for row in completed:
                receipt = json.loads(row["detail"])
                if receipt.get("hold_id") == hold_id:
                    return _j({"status": "CONFIRMED", **receipt})
            if _stopped(S, ctx.session_id):
                _record(S, ctx.session_id, proposal_id, "confirm_booking", "STOPPED", {"hold_id": hold_id})
                S.bus.publish("ExecutionFailed", source="executor", subject=(S.proposals.get(proposal_id) or {}).get("person_id"),
                              payload={"proposal_id": proposal_id, "reason": "사용자가 중지함", "external_writes": 0})
                return "STOPPED_BY_USER: 사용자가 중지했습니다. 확정하지 않았습니다."
            # 확인과 확정 사이에 제안의 취소나 변경이 끼어들지 않도록 함께 직렬화한다.
            p, hold = S.proposals.get(proposal_id), S.booking.get_hold(hold_id)
            problem = None
            if p is None or hold is None:
                problem = "제안 또는 선점 내역을 찾을 수 없습니다."
            elif p["status"] in CLOSED:
                problem = f"제안이 이미 {p['status']} 상태입니다."
            elif p["version"] != proposal_version:
                problem = f"제안이 v{proposal_version} 에서 v{p['version']} 로 바뀌었습니다."
            else:
                event = S.db.one("SELECT type,payload FROM events WHERE event_id=?", (ctx.event_id,))
                decision = json.loads(event["payload"]) if event and event["type"] == "UserDecision" else {}
                approval = S.db.one("SELECT * FROM approvals WHERE approval_id=? AND session_id=? AND proposal_id=? AND status='APPROVED'",
                                    (decision.get("approval_id"), ctx.session_id, proposal_id))
                action = next((a for a in json.loads(approval["actions"]) if a.get("tool") == "confirm_booking"
                               and a.get("args", {}).get("hold_id") == hold_id
                               and a["args"].get("proposal_id") == proposal_id
                               and a["args"].get("proposal_version") == proposal_version), None) if approval else None
                if decision.get("decision") != "approve" or not action:
                    problem = "이 예약과 제안 버전에 대한 사용자 승인 기록을 찾을 수 없습니다."
                else:
                    target = action.get("target") or {}
                    fields = ("title", "date", "option", "quantity", "unit_price", "total")
                    if not target or any(target.get(k) != hold.get(k) for k in fields):
                        problem = "선점 내역이 사용자가 승인한 대상이나 금액과 다릅니다."
                    else:
                        ex = p["body"].get("execution") or {}
                        fields = ("listing_id", "option", "quantity")
                        prices = tuple(k for k in ("unit_price", "total") if ex.get(k) is not None)
                        diff = {k: (ex.get(k), hold.get(k)) for k in (*fields, *prices) if ex.get(k) != hold.get(k)}
                        if diff:
                            problem = f"선점한 내용이 제안과 다릅니다: {diff}"
            if problem:
                _record(S, ctx.session_id, proposal_id, "confirm_booking", "NEEDS_REAPPROVAL", {"hold_id": hold_id, "problem": problem})
                return f"NEEDS_REAPPROVAL: {problem} 확정하지 않았습니다. 최신 제안을 다시 읽고 사용자에게 알리세요."
            try:
                receipt = S.booking.confirm(hold_id)
            except ValueError as exc:
                _record(S, ctx.session_id, proposal_id, "confirm_booking", "FAILED", {"hold_id": hold_id, "reason": str(exc)})
                S.bus.publish("ExecutionFailed", source="executor", subject=p["person_id"],
                              payload={"proposal_id": proposal_id, "reason": str(exc), "external_writes": 0})
                return f"실패: {exc} 예약을 확정하지 않았습니다."
            _record(S, ctx.session_id, proposal_id, "confirm_booking", "CONFIRMED", receipt)
            S.proposals.set_status(proposal_id, "EXECUTING")
            S.bus.publish("ExecutionCompleted", source="executor", subject=p["person_id"],
                          payload={"proposal_id": proposal_id, "version": proposal_version, "receipt": receipt})
            n = S.cfg.notification       # 맡긴 일이 끝났다는 알림은 규칙으로 보낸다. 글은 영수증의 값으로 채운다
            S.notifications.request(proposal_id=proposal_id, stage="result", urgency="high", title=n.result_title,
                                    body=n.result_body.format(**receipt), reason="예약 확정")
        return _j({"status": "CONFIRMED", **receipt})
    return confirm_booking


@tool
def add_calendar_event(S: Services):
    def add_calendar_event(title: str, start: str, end: str, proposal_id: str, note: str = "", runtime: ToolRuntime = None) -> str:
        """확정된 예약을 사용자 캘린더에 올린다. 이 제안의 예약이 확정된 뒤에만 쓸 수 있다. 상대를 초대하지 않는다."""
        ctx = runtime.context
        with S.db.tx():
            ok = S.db.one("SELECT 1 FROM executions WHERE proposal_id=? AND step='confirm_booking' AND status='CONFIRMED'", (proposal_id,))
            if not ok:
                return "거부됨: 이 제안에 확정된 예약이 없습니다."
            previous = S.db.one("SELECT detail FROM executions WHERE proposal_id=? AND step='add_calendar_event' "
                                "AND status='OK' ORDER BY id DESC LIMIT 1", (proposal_id,))
            if previous:
                saved = json.loads(previous["detail"])
                if saved.get("title") == title and saved.get("start") == start and saved.get("end", end) == end:
                    return _j({"calendar_event_id": saved["calendar_event_id"]})
                return "거부됨: 이 예약의 일정이 이미 등록되어 있습니다. 기존 일정을 확인하세요."
            tz = S.cfg.runtime.timezone
            eid = S.calendar.add(title=title, start=parse_dt(start, tz), end=parse_dt(end, tz), note=note)
            _record(S, ctx.session_id, proposal_id, "add_calendar_event", "OK",
                    {"calendar_event_id": eid, "title": title, "start": start, "end": end})
            return _j({"calendar_event_id": eid})
    return add_calendar_event


def build_tools(names: list[str], S: Services) -> list[Callable]:
    missing = [n for n in names if n not in TOOLS]
    if missing:
        raise KeyError(f"등록되지 않은 도구: {missing}")
    return [TOOLS[n](S) for n in names]
