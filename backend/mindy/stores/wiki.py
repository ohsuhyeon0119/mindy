"""Relationship Wiki. 디스크의 Markdown 폴더이며 Human Modeling 만 쓴다. 색인은 코드가 만든다."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

INDEX = "AGENTS.md"


WATCHING, PERSON, TRAITS = "## 지켜보는 것", "## 이 사람", "### 사람됨"
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class Wiki:
    def __init__(self, root: Path, header: str) -> None:
        self.root, self.header = root, header
        for sub in ("people", "topics"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        if not (root / INDEX).exists():
            self.rebuild_index()

    def files(self) -> list[Path]:
        return sorted(p for p in self.root.rglob("*.md") if p.name != INDEX)

    def snapshot(self) -> dict[str, str]:
        return {str(p.relative_to(self.root)): hashlib.sha1(p.read_bytes()).hexdigest() for p in self.files()}

    @staticmethod
    def diff(before: dict[str, str], after: dict[str, str]) -> list[str]:
        return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))

    @staticmethod
    def _blocks(text: str) -> list[tuple[str, list[str]]]:
        """문서를 (제목 줄, 그 아래 줄들)로 나눈다. 같은 제목이 두 번 쓰였으면 앞의 것에 합치고 똑같은 줄은 한 번만 둔다."""
        blocks: list[tuple[str, list[str]]] = [("", [])]      # 첫 블록은 제목 앞부분
        index: dict[str, int] = {}
        cur = 0
        for line in text.splitlines():
            if line.startswith(("## ", "### ")):
                if line.rstrip() not in index:
                    blocks.append((line.rstrip(), []))
                    index[line.rstrip()] = len(blocks) - 1
                cur = index[line.rstrip()]
            elif line.strip() and line not in blocks[cur][1]:
                blocks[cur][1].append(line)
        return blocks

    @staticmethod
    def _join(blocks: list[tuple[str, list[str]]]) -> str:
        out: list[str] = []
        for head, lines in blocks:
            if head:
                out += ["", head]
            out += lines
        return "\n".join(out).strip() + "\n"

    def tidy(self, promote_after: int = 0) -> None:
        """문서의 모양을 바로잡는다. 겹친 섹션을 합치고, promote_after 가 있으면 "지켜보는 것"에서 서로 다른 날이
        그만큼 쌓인 줄을 "사람됨"으로 옮긴다. 횟수는 셀 수 있는 것이라 모델의 판단에 맡기지 않는다. 줄의 내용은 고치지 않는다."""
        for p in self.files():
            before = p.read_text(encoding="utf-8")
            blocks = self._blocks(before)
            heads = [h for h, _ in blocks]
            if promote_after and WATCHING in heads:
                watch = blocks[heads.index(WATCHING)][1]
                ripe = [l for l in watch if len(set(_DATE.findall(l.partition("본 날:")[2]))) >= promote_after]
                if ripe:
                    for l in ripe:
                        watch.remove(l)
                    if TRAITS not in heads:
                        if PERSON not in heads:
                            at = heads.index("## 관계") + 1 if "## 관계" in heads else 1
                            blocks.insert(at, (PERSON, []))
                            heads.insert(at, PERSON)
                        at = heads.index(PERSON) + 1
                        while at < len(heads) and heads[at].startswith("### "):
                            at += 1
                        blocks.insert(at, (TRAITS, []))
                        heads.insert(at, TRAITS)
                    traits = blocks[heads.index(TRAITS)][1]
                    for l in ripe:      # "… 본 날: a, b, c (근거)" → "… 본 날: a, b, c (추정, 근거)"
                        body, _, refs = l.rpartition(" (")
                        traits.append(f"{body} (추정, {refs}" if body else l)
            text = self._join([(h, ls) for h, ls in blocks if not (h == WATCHING and not ls)])
            if text != before:
                p.write_text(text, encoding="utf-8")

    def rebuild_index(self) -> None:
        lines = [self.header.rstrip(), "", "## 지금 있는 문서", ""]
        for p in self.files():
            first = next((l.lstrip("# ").strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()), "")
            lines.append(f"- `/memory/{p.relative_to(self.root)}` — {first}")
        if not self.files():
            lines.append("- (아직 없음)")
        (self.root / INDEX).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def reset(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
        self.__init__(self.root, self.header)
