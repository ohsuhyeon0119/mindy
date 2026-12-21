"""가명 처리. 모델과 실행 기록에는 가명만 가고, 사용자에게 보일 때만 되돌린다.

기존 pii/ 의 로컬 필터를 붙일 때는 같은 encode/decode 를 구현해 바꿔 끼운다.
"""
from __future__ import annotations

import re

from mindy.config import Config
from mindy.stores.people import PeopleStore

_PATTERNS = {
    "phone": (re.compile(r"01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}"), "[전화번호]"),
    "email": (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[이메일]"),
}


# 조사: (받침 있을 때, 받침 없을 때)
_PARTICLES = {"이": ("이", "가"), "가": ("이", "가"), "은": ("은", "는"), "는": ("은", "는"), "을": ("을", "를"), "를": ("을", "를"),
              "과": ("과", "와"), "와": ("과", "와")}


_TITLES = re.compile(r"(엄마|아빠|어머니|아버지|할머니|할아버지|이모|고모|삼촌|언니|누나|오빠|형|선배|님)$")


def is_title(name: str) -> bool:
    """사람을 부르는 말이 이름이 아니라 호칭인가."""
    return bool(_TITLES.search(name or ""))


class Pseudonymizer:
    ME = "p_me"      # 사용자 자신. 이름은 모델에 가지 않고, 보일 때만 바뀐다

    def __init__(self, cfg: Config, people: PeopleStore, prefs=None) -> None:
        self.cfg, self.people, self.prefs = cfg, people, prefs

    def _known(self) -> list[dict]:
        name = (self.prefs.get("user_name") if self.prefs else None) or ""
        me = {"person_id": self.ME, "display_name": name or self.cfg.voice_limits.user_fallback, "aliases": [], "real": bool(name)}
        return [*self.people.list(), me]

    def _pairs(self) -> list[tuple[str, str]]:
        pairs = []
        for p in self._known():
            if p.get("real") is False:
                continue
            for name in [p["display_name"], *p["aliases"]]:
                if name and name != p["person_id"]:
                    pairs.append((name, p["person_id"]))
        return sorted(pairs, key=lambda x: -len(x[0]))

    def encode(self, text: str) -> str:
        if self.cfg.privacy.mode == "off":
            return text
        for name, pid in self._pairs():
            text = text.replace(name, pid)
        for key in self.cfg.privacy.mask_patterns:
            pat, repl = _PATTERNS[key]
            text = pat.sub(repl, text)
        return text

    def decode(self, text: str) -> str:
        """가명을 이름으로 되돌린다. 이름의 받침에 따라 바로 뒤의 조사도 맞춘다(p_x가 → 지은이)."""
        for p in sorted(self._known(), key=lambda p: -len(p["person_id"])):
            name = p["display_name"]
            if is_title(name):      # 이름이 이미 호칭이면(엄마, 선배, 교수님) 뒤의 "님"을 뗀다
                text = re.sub(re.escape(p["person_id"]) + r" ?님", p["person_id"], text)
            last = ord(name[-1]) if name else 0
            if 0xAC00 <= last <= 0xD7A3:
                batchim = (last - 0xAC00) % 28 != 0
                text = re.sub(re.escape(p["person_id"]) + r"( ?)(%s)(?![가-힣])" % "|".join(_PARTICLES), 
                              lambda m: name + m.group(1) + (_PARTICLES[m.group(2)][0] if batchim else _PARTICLES[m.group(2)][1]), text)
            text = text.replace(p["person_id"], name)
        return text

    def resolve_room(self, room: str) -> str | None:
        """방 이름으로 사람을 찾는다. 살피기로 고른 사람이 아니면 None 이고, 그 방은 읽지 않는다."""
        for p in self.people.list():
            if room in (p["person_id"], p["display_name"], *p["aliases"]):
                return p["person_id"]
        return None
