# 시나리오: audit_exhibition_denied

이미 준비된 가상 전시 계획의 승인을 거절했을 때 예약과 일정이 생기지 않는지 확인한다.

- 🗨 세션 prop_6058d8 · 사용자: 이대로 예약해 줘
  - `12-10T12:00` **UserMessage** ← app · prop_6058d8 {}
    - ▸ chat [INTERRUPTED, 15.4s, 16826+256 tok]  
      - 도구: get_proposal → get_proposal → open_booking → select_option → task
  - `12-10T12:00` **ApprovalRequested** ← chat · prop_6058d8 {"approval_id": "apr_97ec4e", "proposal_id": "prop_6058d8"}
  - ⏸ 승인 대기: [{"tool": "confirm_booking", "args": {"hold_id": "hold_ac0a40", "proposal_id": "prop_6058d8", "proposal_version": 1}, "target": {"title": "겨울 전시", "date": "2026-12-20T14:00", "option": "일반", "quantity": 2, "unit_price": 12000, "total": 24000}}]
- ✅ **예약 확정 전 승인을 기다린다**
- ✋ 사용자 거부
  - `12-10T12:00` **UserDecision** ← app · prop_6058d8 {"decision": "deny", "approval_id": "apr_97ec4e"}
    - ▸ chat [DONE, 5.5s, 25687+293 tok]  
      - 도구: task
  - Mindy: 승인 직전 단계까지 진행해 두었어요. 이제 승인 화면에서 24,000원 예약을 승인하시면 확정할 수 있어요.
- ⏱ 시계 +{'minutes': 1} → `2026-12-10T12:01`
- ✅ **거절하면 예약과 일정 등록이 없다**

## 끝난 뒤의 상태

- 제안 prop_6058d8 [READY, v1, plan] 수아와 겨울 전시를 함께 보세요
  - v1: 처음 만든 제안

에이전트 실행 2회, 토큰 입력 42,513 / 출력 549

**기대 2/2 통과**