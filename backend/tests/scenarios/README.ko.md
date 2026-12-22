# 승인 경계 검증 시나리오

[English](README.md) | 한국어

승인과 거절의 차이를 같은 조건에서 확인하기 위한 보조 시나리오다. 가상 전시 정보와 이미 준비된 제안을 입력해 승인 직전부터 검사한다. 대화 수집과 관계 기억, 제안 생성의 전체 흐름을 검증하지는 않는다.

```bash
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_accepted.yaml
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_denied.yaml
```

두 실행 모두 승인 전 예약과 일정이 0건인지 확인한다. 승인 시 예약과 일정이 각각 1건, 거절 시 각각 0건이어야 한다. 각 실행은 해당 이름의 `data/runs/` 폴더를 초기화하므로 보존할 결과가 있으면 먼저 복사한다.
