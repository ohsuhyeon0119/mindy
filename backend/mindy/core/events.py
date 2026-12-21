"""이벤트와 명령의 이름, 봉투."""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from typing import Any

# 이름 → (종류, 설명). 새 이벤트는 여기에 한 줄 추가하고 config/agents.toml 에서 구독시킨다.
EVENT_TYPES: dict[str, tuple[str, str]] = {
    "MessagesReceived": ("event", "새 메시지 묶음이 저장됨"),
    "ProfileChanged": ("event", "온보딩·사람 정보가 바뀜"),
    "MemoryUpdated": ("event", "Wiki 파일이 실제로 바뀜"),
    "WatchDue": ("event", "감시 예정 시각"),
    "WatchHit": ("event", "감시 목표에 맞는 새 소식"),
    "CheckDue": ("event", "재평가 예약 시각"),
    "SilenceDetected": ("event", "연락 주기보다 오래 조용함"),
    "ProposalCreated": ("event", "제안이 생김"),
    "ProposalUpdated": ("event", "제안이 바뀜"),
    "ProposalResolved": ("event", "제안이 끝남"),
    "NotificationRequested": ("event", "알릴 가치가 있다고 판단"),
    "NotificationSent": ("event", "알림이 실제로 나감"),
    "UserMessage": ("event", "세션에서 사용자 입력"),
    "UserDecision": ("event", "승인·거절·미루기·되돌리기·중지"),
    "ApprovalRequested": ("event", "외부 도구 직전에 정지"),
    "ExecutionProgressed": ("event", "실행 단계 변화"),
    "ExecutionCompleted": ("event", "실행 완료, 영수증 확인"),
    "ExecutionFailed": ("event", "실행 실패 또는 중단"),
    "UpdateMemory": ("command", "기억 정정 요청"),
    "CreateProposal": ("command", "제안 생성 요청"),
    "UpdateProposal": ("command", "제안 수정 요청"),
}


@dataclass(frozen=True)
class Envelope:
    event_id: str
    kind: str
    type: str
    source: str
    subject: str | None
    payload: dict[str, Any]
    occurred_at: str
    correlation_id: str
    causation_id: str | None = None
    seq: int = 0


@dataclass
class RunContext:
    """에이전트 실행 하나의 맥락. Deep Agents 의 context 로 전달되어 도구와 미들웨어가 읽는다."""
    agent: str
    run_id: str
    event_id: str
    event_type: str
    correlation_id: str
    subject: str | None
    now: str
    session_id: str | None = None
    scratch: dict[str, Any] = field(default_factory=dict)


# 에이전트 실행 밖(스케줄러, 앱 입력)에서 발행할 때의 원인 추적용
current_cause: contextvars.ContextVar[Envelope | None] = contextvars.ContextVar("current_cause", default=None)
