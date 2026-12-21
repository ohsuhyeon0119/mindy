"""에이전트가 실행 끝에 돌려주는 구조화된 결과. config/agents.toml 의 response 값이 여기의 이름이다."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class MemoryResult(BaseModel):
    changed: bool = Field(description="Wiki 문서를 실제로 고쳤는가")
    summary: str = Field(description="무엇을 왜 바꿨는지, 또는 왜 바꾸지 않았는지 한두 문장")
    evidence_refs: list[str] = Field(default_factory=list, description="근거가 된 메시지 ID")


class Decision(BaseModel):
    decisions: list[Literal["IGNORE", "CREATE", "UPDATE", "RESOLVE", "CANCEL", "REGISTER_WATCH", "SCHEDULE_CHECK", "NOTIFY"]] = Field(
        description="이번 실행에서 실제로 한 일. 아무것도 하지 않았으면 IGNORE 하나")
    proposal_ids: list[str] = Field(default_factory=list)
    reason: str = Field(description="판단의 근거 요약. 침묵했다면 왜 침묵했는지")
    evidence_refs: list[str] = Field(default_factory=list, description="근거가 된 메시지 ID, 문서 경로, 정보원 항목 ID")


class WatchResult(BaseModel):
    found: bool = Field(description="report_finding 으로 새 소식을 보고했는가")
    summary: str = Field(description="어디를 봤고 무엇을 확인했는지 한두 문장")


RESPONSES = {"MemoryResult": MemoryResult, "Decision": Decision, "WatchResult": WatchResult}
