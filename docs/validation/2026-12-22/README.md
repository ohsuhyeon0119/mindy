# 2026년 12월 22일 실행 기록

제출용 코드에서 가상 시나리오를 실행한 기록이다. 시나리오의 인물, 대화, 스토리, 외부 정보와 예약 결과는 모두 가상 데이터다. 모델 판단은 실제 모델을 호출했다. 보고서의 화면 캡처와 이 폴더의 실행 기록은 별개의 실행이다.

| 실행 | 확인 내용 | 결과 | 전체 실행 보고서 |
| --- | --- | --- | --- |
| 공연 계획 | 외부 소식에 따른 제안, 대화와 선호 반영, 승인 후 가상 예약 | 기대 조건 9/9 | [공연](date_course/report.md) |
| 결과 후 안부 | 연락할 시점 판단, 이미 연락한 상대에 대한 침묵, 연락 후 제안 정리 | 기대 조건 4/4 | [안부](result_checkin/report.md) |
| 생일 선물 | 스토리와 대화에 나타난 생일 및 관심사를 바탕으로 제안 | 기대 조건 5/5 | [생일](birthday_gift/report.md) |
| 승인 거절 | 준비된 전시 예약 제안을 거절했을 때 외부 실행 중단 | 기대 조건 2/2 | [거절](audit_exhibition_denied/report.md) |

거절 사례는 준비된 제안에서 시작하는 부분 검증이다. 공연 실행에서는 기대 조건이 통과했지만 두 에이전트 실행에서 최종 응답의 판단 표기와 실제 발생 이벤트가 서로 달랐다. 해당 경고는 보고서에 보존했다. 생일 실행의 trace에는 검색 도구 호출 인자가 한 차례 유효성 검사를 통과하지 못한 기록도 있다. 이후 실행은 이어졌고 시나리오 기대 조건은 통과했다.

## 핵심 trace

각 JSON은 LangSmith에서 해당 실행 트리와 하위 도구 호출을 내려받은 것이다. 입력, 도구 호출, 응답과 오류를 확인할 수 있다. 실행 환경의 사용자 경로만 `<project>/`로 바꾸었다. 원본 LangSmith 링크와 실행 ID는 [목록](traces/index.json)에 있으며, 원본을 보려면 워크스페이스 접근 권한이 필요하다.

| 사례 | trace | 관련 전체 실행 |
| --- | --- | --- |
| 안부 제안 | [checkin_proposal.json](traces/checkin_proposal.json) | [안부](result_checkin/report.md) |
| 이미 연락한 경우 침묵 | [already_contacted_silence.json](traces/already_contacted_silence.json) | [안부](result_checkin/report.md) |
| 연락 후 제안 정리 | [contact_resolved.json](traces/contact_resolved.json) | [안부](result_checkin/report.md) |
| 생일 선물 제안 | [birthday_gift.json](traces/birthday_gift.json) | [생일](birthday_gift/report.md) |
| 승인 후 가상 예약 | [booking_approved.json](traces/booking_approved.json) | [공연](date_course/report.md) |
| 승인 거절 | [booking_denied.json](traces/booking_denied.json) | [거절](audit_exhibition_denied/report.md) |

각 실행 폴더의 `mindy.db`, `world.json`, `outbox.jsonl`, `memory/`는 해당 실행이 남긴 가상 상태다. 같은 시나리오를 새로 실행하면 결과가 달라질 수 있으며, 원래 실행 기록을 덮어쓰지 않도록 백엔드의 실행 경로와 이 보관 폴더를 분리했다.

## iOS Simulator 재현

안부 시나리오는 별도의 iOS Simulator와 재현 콘솔에서도 다시 실행했다. 가상 시간을 진행하며 사용자 입력과 대화를 시나리오에서 공급했고, 같은 실행에서 확인 조건 4개가 모두 통과했다. 아래 화면과 `simulator_checkin` 폴더의 단계별 JSON 및 최종 DB는 이 시뮬레이터 실행에 속한다. 위 표의 CLI 실행 및 LangSmith trace와는 별도다.

| 제안 전 | 안부 제안 | 연락 후 정리 |
| --- | --- | --- |
| ![제안 전 홈](simulator_checkin/01_initial.png) | ![안부를 제안한 홈](simulator_checkin/02_proposal.png) | ![제안 정리 후 홈](simulator_checkin/04_resolved.png) |

단계별 확인 결과는 [제안 전](simulator_checkin/01_initial.json), [제안 생성](simulator_checkin/02_proposal.json), [중복 방지](simulator_checkin/03_no_duplicate.json), [연락 후 정리](simulator_checkin/04_resolved.json)에서 확인할 수 있다.
