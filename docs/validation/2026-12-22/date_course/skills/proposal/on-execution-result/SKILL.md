---
name: on-execution-result
description: ExecutionCompleted, ExecutionFailed 이벤트를 받았을 때. 실행 결과를 제안 상태에 반영하고 딸린 감시를 정리하는 절차.
---

# 실행 결과가 왔을 때

## ExecutionCompleted

1. `get_proposal` 로 제안을 읽고, 영수증의 내용(종류, 수량, 날짜)이 제안과 맞는지 본다.
2. `resolve_proposal(COMPLETED)`. 사유에 예약 번호를 적는다.
3. 그 제안에 딸린 Watch 가 있으면 `cancel_watch`.
4. 알림은 요청하지 않는다. 결과는 사용자가 진행을 맡긴 세션에 이미 보인다.

## ExecutionFailed

제안은 열어 둔다. 사용자가 중지한 것이면 아무것도 하지 않는다. 품절이나 가격 변동이면 제안을 지금 사실에 맞게 고치고, 승인할 수 없는 상태이므로 `PROPOSED` 로 내린다.
