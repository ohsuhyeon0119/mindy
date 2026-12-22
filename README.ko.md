<div align="center">

# <img src="ios/Mindy/Mindy/Assets.xcassets/MindyIcon.imageset/mindy.png" width="40" height="40" alt=""> Mindy

사람이 사람을 더 잘 챙기도록 도와주는 에이전트, Mindy.

[English](README.md) | 한국어

[개요](#개요) | [아키텍처](#아키텍처) | [기술 스택](#기술-스택) | [시작하기](#시작하기) | [재현](#재현) | [평가와 검증](#평가와-검증) | [실행 기록](#실행-기록)

</div>

![대화에서 관심사를 발견하고 기회를 살펴 행동을 제안하는 Mindy](docs/images/mindy-concept.png)

## 개요

Mindy는 관계의 맥락에서 필요한 행동의 순간을 발견하고, 사용자가 직접 실천할 수 있도록 다음 단계를 준비하고 제안하는 개인 에이전트다.

<table>
<tr>
<td width="52%">
<p>상대가 표현한 사소한 선호나 경험을 기억하고 적절한 순간에 관심을 표현하는 일은 세심함을 전하는 방법이 될 수 있다. 하지만 일상에서 나누는 대화가 쌓일수록 그 맥락을 기억하지 못하고 행동할 때를 놓치는 경우가 많다. 이 문제를 해결하기 위해 고안한 Mindy는 사용자가 매번 질문하지 않아도 대화와 시간, 외부 정보의 변화에서 행동 기회를 찾는다. 필요한 경우 조사를 거쳐 구체적인 계획을 만들어 제안하고, 허락을 받아 행동한다.</p>
<p>공연 데이트, 안부 연락, 생일 선물 시나리오와 실행 기록을 통해 동작과 구현 범위, 한계를 살펴본다.</p>
<p><em>화면은 가상 인물과 가상 데이터를 사용한 시연 장면이다.</em></p>
</td>
<td width="48%" align="center"><img src="docs/images/mindy-app-overview.png" alt="Mindy 홈 카드와 제안 상세 화면" width="440"></td>
</tr>
</table>

LangChain Personal Agent Hackathon 참가작이며 팀명은 지구최강에이전트다.

## 어떤 문제를 푸는가

가까운 사람이 지나가듯 말한 관심사나 중요한 일을 기억하고 싶어도 모든 대화와 일정을 일일이 확인하기는 어렵다. 기억하더라도 언제 다시 말을 꺼내고 무엇을 준비해야 할지 막막할 수 있다.

Mindy는 사용자가 허용한 대화와 스토리에서 취향과 중요한 일정을 기억한다. 이후 관련 소식이 나오거나 일정이 다가오면 연락할 때인지 살피고, 필요한 정보를 찾아 제안한다.

| Mindy 사용 전 | Mindy 사용 후 |
| --- | --- |
| 대화에서 들은 관심사를 기억하고 관련 소식을 직접 찾아야 한다. | 대화 내용을 기억하고 관련 소식이 나오면 알려 준다. |
| 누구에게 언제 말을 꺼낼지, 무엇을 준비할지 다시 생각해야 한다. | 상대와의 이력에 맞는 제안과 바로 살펴볼 수 있는 후보를 준비한다. |
| 상황이 바뀌면 기존에 생각한 계획을 다시 맞춰야 한다. | 사용자의 선호와 새 대화를 반영해 진행 중인 제안을 갱신한다. |

## 앱 화면

가상 인물과 가상 데이터를 사용한 앱 시연 화면이다. 아래 실행 기록은 이 화면과 별도로 실행한 결과다.

| 대화에서 관심사 발견 | 공연 제안 | 제안의 근거 | 승인 대기 |
| --- | --- | --- | --- |
| ![공연 이야기를 나누는 대화](docs/screenshots/conversation.png) | ![공연 제안](docs/screenshots/proposal.png) | ![제안의 근거](docs/screenshots/rationale.png) | ![예약 승인 요청](docs/screenshots/approval.png) |

| 친구가 본 스토리 | 생일 선물 제안 | 결과 후 안부 제안 |
| --- | --- | --- |
| ![사용자가 본 친구의 스토리](docs/screenshots/story.png) | ![생일 선물 후보](docs/screenshots/birthday.png) | ![친구의 결과를 챙기는 제안](docs/screenshots/checkin.png) |

## 아키텍처

![Mindy 아키텍처](docs/architecture/mindy-architecture.png)

대화와 스토리, 외부 소식, 시간 변화가 들어오면 수집기와 스케줄러가 이벤트를 발행한다. SQLite 기반 이벤트 버스가 이를 구독 중인 에이전트에 전달한다. 에이전트는 관계 기억 Wiki와 기존 제안, 필요한 원문을 읽고 판단한다. 새로운 제안은 앱의 홈 카드에 표시되며, 사용자는 제안의 근거를 확인하고 대화로 수정을 요청할 수 있다.

에이전트는 LangChain Deep Agents로 구현했다. [에이전트 생성 코드](backend/mindy/agents/factory.py)는 [설정 파일](backend/config/agents.toml)에 선언된 모델과 도구, 프롬프트, 스킬, 메모리 권한을 읽어 `create_deep_agent`로 각 에이전트를 구성한다. 에이전트 간 결과는 [이벤트 버스](backend/mindy/core/bus.py)를 통해 전달된다. 이벤트별 처리와 도구 구현은 [consumers.py](backend/mindy/agents/consumers.py)와 [tools.py](backend/mindy/agents/tools.py)에서 확인할 수 있다.

| 에이전트 | 역할과 구현 | 관련 코드 |
| --- | --- | --- |
| Human Modeling Agent | 새 대화와 스토리에서 상대의 취향, 사건, 함께하기로 한 일을 파악한다. 원문과 기존 문서를 확인하고 관계 기억 Wiki를 갱신한다. 직접 한 말과 추정은 구분해 기록한다. | [프롬프트](backend/prompts/agents/human_modeling.md), [Wiki 작성 스킬](backend/skills/human_modeling/wiki-writing/SKILL.md), [Wiki 저장소](backend/mindy/stores/wiki.py) |
| Proposal Agent | 관계 기억, 대화 원문, 사용자 선호와 기존 제안을 확인해 행동을 제안할지 판단한다. 당장 제안할 필요가 없으면 나중에 다시 확인하거나 관련 소식을 지켜본다. 조사할 일이 있으면 researcher 서브에이전트에 맡긴다. | [프롬프트](backend/prompts/agents/proposal.md), [판단 스킬](backend/skills/proposal/), [researcher](backend/prompts/subagents/researcher.md) |
| Web Monitoring Agent | Proposal Agent가 등록한 감시 대상에 맞춰 외부 소식을 검색하고 원문을 확인한다. 조건에 맞는 소식을 찾으면 이벤트를 발행해 Proposal Agent에 전달한다. | [프롬프트](backend/prompts/agents/web_monitoring.md), [출처 확인 스킬](backend/skills/web_monitoring/source-vetting/SKILL.md) |
| Chat Supervisor Agent | 제안에 관한 사용자의 질문에 답하고 근거를 보여 준다. 사용자가 선호를 알려 주거나 수정을 요청하면 기억과 제안의 갱신을 요청한다. 실행 요청은 executor 서브에이전트에 넘기며, 예약 확정 도구는 사용자 승인 전에 멈춘다. | [프롬프트](backend/prompts/agents/chat.md), [대화 스킬](backend/skills/chat/session-guide/SKILL.md), [executor](backend/prompts/subagents/executor.md) |

관계 기억은 [Wiki 저장소](backend/mindy/stores/wiki.py)에, 제안과 상태 변경은 [제안 저장소](backend/mindy/stores/proposals.py)에 기록한다. [수집기](backend/mindy/core/collector.py)는 메시지를 모아 이벤트로 전달한다. 시연의 예약과 캘린더 등록은 mock 환경에서 실행한다.

## 기술 스택

| 구분 | 기술 |
| --- | --- |
| 에이전트 | LangChain Deep Agents, LangChain, LangGraph, OpenAI 모델 |
| 백엔드와 저장 | Python 3.13, SQLite, 파일 기반 관계 기억 Wiki |
| iOS 앱 | Swift, SwiftUI, Xcode, iOS Simulator |
| 웹과 데이터 수집 | Playwright, 카카오톡 및 Instagram 커넥터 |
| 재현과 검증 | 가상 시계, mock 시나리오, pytest, LangSmith trace |

자세한 설정과 실행 방법은 [백엔드 안내](backend/README.ko.md)에 있다.

## 시작하기

mock 재현에는 실제 계정이나 개인정보가 필요 없다. 시나리오 실행기와 재현 콘솔은 실제 어댑터 설정과 관계없이 mock 소스만 사용한다. 등장인물, 대화, 스토리, 공연, 식당과 예약은 모두 가상이다. 에이전트는 실제 모델을 호출하므로 API 비용이 발생하며, 결과는 실행마다 달라질 수 있다. 앱 화면과 예시 데이터, 실행 결과는 한국어로 제공한다.

필요한 환경은 Python 3.13, [uv](https://docs.astral.sh/uv/), OpenAI API 키다. 앱 화면까지 확인하려면 macOS와 Xcode, iOS Simulator가 추가로 필요하다.

```bash
git clone https://github.com/ohsuhyeon0119/mindy.git
cd mindy
git checkout submission-2026-12-22
```

제출 기준 커밋은 `submission-2026-12-22` 태그로 고정했다. 실제 커밋 해시는 `git rev-parse submission-2026-12-22`로 확인할 수 있다.

1. 저장소 루트의 `.env`에 자신의 키를 설정한다. `OPENAI_API_KEY`, `LANGSMITH_API_KEY`라는 이름도 인식한다. 파일을 공유하거나 저장소에 올리지 않는다.

   ```dotenv
   OPEN_API_KEY=여기에_본인의_OpenAI_API_키
   # 선택: LangSmith 추적을 사용할 때만 입력
   LANG_API_KEY=여기에_본인의_LangSmith_API_키
   ```

2. 백엔드 의존성을 설치하고 모델 호출 없는 테스트를 실행한다.

   ```bash
   cd backend
   uv sync
   .venv/bin/python -m pytest -q
   ```

## 재현

### 시나리오 실행

백엔드 디렉터리에서 원하는 가상 시나리오를 하나씩 실행한다. 각 명령은 모델을 호출한다.

```bash
.venv/bin/python -m mindy.harness.run scenarios/date_course.yaml
.venv/bin/python -m mindy.harness.run scenarios/birthday_gift.yaml
.venv/bin/python -m mindy.harness.run scenarios/result_checkin.yaml
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_denied.yaml
```

입력과 도구 호출, 판단, 기대 조건의 결과는 `backend/data/runs/<시나리오>/report.md`에 생성된다. 승인 거절 시나리오의 폴더 이름은 `audit_exhibition_denied`다. 같은 시나리오를 다시 시작하면 해당 실행 폴더가 초기화되므로 보관할 결과는 미리 복사한다. 같은 시나리오를 동시에 실행하지 않는다. 시나리오별 단계와 검증 조건은 [시나리오 안내](backend/scenarios/README.ko.md)에 있다.

### iOS 앱에서 단계별로 확인하기

1. 위와 같이 키와 의존성을 준비한 뒤 `backend` 디렉터리에서 다음을 실행한다.

   ```bash
   .venv/bin/python -m mindy.harness.console 8765
   ```

2. 브라우저에서 `http://127.0.0.1:8765`를 열고 시나리오를 선택해 `불러오기`를 누른다. `다음 단계` 또는 `다음 확인까지`를 누르면 시나리오에 따라 가상 메시지와 외부 소식이 입력되고 시간이 흐른다. 콘솔에서 직접 입력할 수도 있다.
3. Xcode에서 `ios/Mindy/Mindy.xcodeproj`와 `ios/MockTalk/MockTalk.xcodeproj`를 각각 열고 같은 iPhone Simulator에 빌드해 설치한다. 처음 실행된 앱들을 종료한 뒤 터미널에서 서버 주소를 지정해 다시 실행한다. 인자가 없으면 Mindy는 자체 목업 데이터를 사용한다.

   ```bash
   xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8765
   xcrun simctl launch booted com.example.mocktalk -mockServer http://127.0.0.1:8765 -room jieun
   ```

   가상 Instagram 앱의 프로젝트는 `ios/MockGram/MockGram.xcodeproj`다. 사용할 때는 마찬가지로 빌드해 설치하고 `-mockServer http://127.0.0.1:8765` 실행 인자를 설정한다.
4. 시나리오를 진행하면서 Mindy의 홈 카드와 대화, 승인 요청을 확인한다. 잠금화면 알림 설정과 시뮬레이터 실행 명령은 [백엔드의 iOS 실행 안내](backend/README.ko.md#ios-앱과-함께-돌리기)를 참고한다.

이 콘솔은 시나리오를 다시 불러올 때 `backend/data/runs/console`을 초기화한다. 시연의 브라우저 화면은 가상 예약 처리 결과를 재현한 화면이며 실제 예매처에 결제 요청을 보내지 않는다.

## 평가와 검증

Mindy가 관계를 챙기는 데 실제로 도움이 되는지, 필요한 순간을 판단하고 사용자의 선택에 맞춰 일을 마칠 수 있는지 확인했다. 각 항목에서 중요하게 생각한 점과 실행 사례는 다음과 같다.

### 실제 유용성

Mindy의 도움은 상대가 했던 말을 기억하는 데서 끝나지 않는다. 관련 소식을 찾고, 사용자가 고를 수 있는 후보와 상대에게 물어볼 내용을 함께 준비해 관심을 실제 행동으로 옮기는 수고를 줄인다. 공연 실행에서는 친구가 가고 싶어 한 가수의 내한 공고를 찾아 공연과 식당 후보를 제안했고, 생일 실행에서는 친구의 러닝 관심사와 사용자의 예산에 맞는 선물 후보를 준비했다. 안부 실행에서는 면접 결과를 기다리던 친구에게 연락할 때를 알려 주었다. [공연 실행](docs/validation/2026-12-22/date_course/report.md) | [생일 실행](docs/validation/2026-12-22/birthday_gift/report.md) | [안부 실행](docs/validation/2026-12-22/result_checkin/report.md)

### 판단 정확성

관계에 관한 모든 정보를 알림으로 바꾸기보다, 지금 행동할 이유가 있는지와 사용자가 이미 챙긴 일인지 먼저 확인한다. 공연 실행에서 도쿄 공연을 한국 공연 소식과 구분했고, 안부 실행에서는 이미 결과를 묻고 축하한 친구에게 중복 제안하지 않았다. 다른 친구에게는 연락을 제안한 뒤 실제 대화를 확인해 제안을 정리했다. 이런 판단은 중요한 기회는 알려 주면서 이미 끝난 일로 사용자를 다시 방해하지 않는 데 도움이 된다. [공연 실행](docs/validation/2026-12-22/date_course/report.md) | [안부 실행](docs/validation/2026-12-22/result_checkin/report.md)

### 작업 완수

Deep Agents는 기억과 대화 원문을 확인하고 필요한 자료를 조사해 제안한다. 이후 사용자의 요청과 선택을 받아 실행을 준비하고 그 결과까지 제안에 반영한다. 공연 실행에서는 관심사를 기억한 뒤 공고를 확인하고, 바뀐 선호와 친구의 답을 계획에 반영했다. 사용자가 승인하자 가상 예약과 일정 등록을 마쳤다. 발견한 기회를 실제로 진행할 수 있는 단계까지 연결했다는 점에서 의미가 있다. [공연 실행](docs/validation/2026-12-22/date_course/report.md) | [시뮬레이터 재현](docs/validation/2026-12-22/README.ko.md#ios-simulator-재현)

### 개인화

같은 종류의 제안이라도 누구와 어떤 대화를 나눴는지, 사용자가 무엇을 선호하는지에 따라 준비할 내용이 달라진다. 공연 실행에서는 사용자가 날것을 잘 먹지 못한다고 알려 주자 식당 후보가 익힌 메뉴로 바뀌었고, 친구가 스탠딩을 원한다는 대화도 제안에 반영됐다. 생일 실행에서는 사용자가 입력한 생일과 예산에 친구의 러닝 스토리를 더해 선물 후보를 준비했다. 그때그때 달라지는 두 사람의 상황을 반영해 제안을 고를 수 있다는 점에서 유용하다. [공연 실행](docs/validation/2026-12-22/date_course/report.md) | [생일 실행](docs/validation/2026-12-22/birthday_gift/report.md)

### 통제와 추적

상대와 대화하고 무엇을 할지 정하는 사람은 사용자다. Mindy는 예약 확정 전에 대상을 보여 주고 승인을 기다리며, 사용자는 제안에 쓰인 근거와 에이전트의 도구 호출을 확인할 수 있다. 공연 실행에서는 승인 후 가상 예약과 일정이 등록됐고, 별도 전시 예약 실행에서는 거절 후 예약과 일정이 생성되지 않았다. 변경이나 중단 후 이전 승인으로 확정할 수 없는지도 테스트했다. 사용자가 결정권을 갖고, 결정 뒤 실제로 무슨 일이 있었는지 살필 수 있도록 한 구성이다. [승인 후 trace](docs/validation/2026-12-22/traces/booking_approved.json) | [거절 trace](docs/validation/2026-12-22/traces/booking_denied.json) | [승인 테스트](backend/tests/test_booking_safety.py)

실제 모델을 호출한 네 시나리오에서 상태 확인 조건 20개가 통과했다. 별도로 모델 호출 없이 Python 테스트 56개와 Instagram 커넥터 테스트 4개 묶음을 실행했다. 항목별 사례는 [평가 항목별 설명](docs/validation/criteria.ko.md)에, 테스트별 결과와 재실행 방법은 [검증 문서](docs/validation/README.ko.md)에 정리했다.

## 실행 기록

2026년 12월 22일 가상 입력으로 다시 실행한 결과다. 각 trace에는 해당 에이전트의 입력과 응답, 원문이나 상태를 확인한 도구 호출이 담겨 있다. 시나리오 전체 흐름과 검증 조건은 실행 보고서에서 확인할 수 있다.

| 사례 | 입력과 결과 | 실행 trace |
| --- | --- | --- |
| 안부 제안 | 면접 결과 발표 후 연락이 없어 안부를 제안 | [JSON](docs/validation/2026-12-22/traces/checkin_proposal.json) · [LangSmith](https://smith.langchain.com/public/e944db65-a74d-4465-b78a-f856aad43c3d/r) |
| 중복 제안 방지 | 이미 결과를 묻고 축하한 상대에게 중복 제안하지 않음 | [JSON](docs/validation/2026-12-22/traces/already_contacted_silence.json) · [LangSmith](https://smith.langchain.com/public/391e74f1-ab20-45ff-acc6-06bd795c68ad/r) |
| 연락 후 정리 | 새 대화를 확인하고 열린 제안을 해결 처리 | [JSON](docs/validation/2026-12-22/traces/contact_resolved.json) · [LangSmith](https://smith.langchain.com/public/5f9d1dfe-e691-4740-896d-76e212c4c346/r) |
| 생일 선물 | 생일과 관심사를 바탕으로 선물 후보 제안 | [JSON](docs/validation/2026-12-22/traces/birthday_gift.json) · [LangSmith](https://smith.langchain.com/public/83d86452-a839-4fb3-a0b7-edcafa13b485/r) |
| 승인 후 예약 | 공연 예매 승인 후 가상 예약과 일정 등록 | [JSON](docs/validation/2026-12-22/traces/booking_approved.json) · [LangSmith](https://smith.langchain.com/public/c4f2d9cc-45b0-4900-b53c-a311b1290731/r) |
| 승인 거절 | 전시 예약 승인을 거절해 예약과 일정 등록을 진행하지 않음 | [JSON](docs/validation/2026-12-22/traces/booking_denied.json) · [LangSmith](https://smith.langchain.com/public/f1c586fa-05ea-492b-93d5-a66ac14ec87f/r) |

[핵심 실행 기록 평가](docs/validation/2026-12-22/evaluation.ko.md) | [시나리오별 실행 보고서와 검증 범위](docs/validation/2026-12-22/README.ko.md) | [시뮬레이터 실행과 화면](docs/validation/2026-12-22/README.ko.md#ios-simulator-재현) | [LangSmith trace 목록](docs/validation/2026-12-22/traces/index.json)

LangSmith 링크는 공개 공유 링크이며, 같은 내용의 JSON을 저장소에도 보관했다. 승인 거절 사례는 준비된 제안에서 시작해 승인 단계를 확인한 부분 검증이다.

## 선택 사항: 실제 데이터 연동

운영진이 재현할 때는 위 mock 환경을 사용한다. 별도로 설정하면 카카오톡에서 읽은 대화 파일과 Instagram에서 저장한 DM 및 사용자가 본 스토리를 수집할 수 있다. 지정한 웹사이트의 검색 결과와 원문도 읽을 수 있다. 개인 데이터와 계정 설정은 저장소에 포함하지 않는다. 설정 방법과 제약은 [실제 대화 수집과 웹 검색 설정](backend/README.ko.md#선택-사항-실제-대화-수집과-웹-검색)을 참고한다.

실제 데이터 사용은 별도의 선택 설정이 필요하며, mock 재현 콘솔에는 적용되지 않는다. `backend`에서 `uv run python -m mindy.live setup`을 실행하면 수집 소스, 사람과 연결 대상을 설정할 수 있다. 이후 `uv run python -m mindy.live serve`로 실제 데이터 서버를 시작하고 iOS Simulator를 `http://127.0.0.1:8766`에 연결한다. 세부 설정과 커넥터 실행 방법은 위 안내를 참고한다. 실제 웹 어댑터는 Playwright로 허용된 사이트를 열고 검색 및 원문 조회를 수행한다. 공개 웹사이트에서 검색창 입력과 결과 조회를 확인했다. 특정 상용 사이트의 예매와 결제는 구현하거나 검증하지 않았다. 카카오톡은 나와의 채팅을 읽어 백엔드에 수집하는 것까지 확인했다. Instagram은 기존에 저장한 DM과 스토리의 백엔드 수집을 확인했으며 이번 검증에서 계정의 새 데이터를 실시간으로 가져오지는 않았다. 다른 계정과 환경에서는 별도 설정과 확인이 필요하다.

## 디렉터리 구성

```text
backend/       에이전트, 설정, mock 시나리오와 검증 테스트
ios/           Mindy와 MockTalk, MockGram iOS 앱
connectors/    선택형 카카오톡 및 Instagram 수집 커넥터
docs/          아키텍처, 앱 화면, 보관된 실행 기록, 제출 보고서와 시연 영상
```

제출 보고서와 시연 영상은 [docs/submission](docs/submission/)에 있다. 영상 편집 원본과 중간 산출물, 개인 수집 파일은 이 저장소에 포함하지 않는다.

## 알려진 한계

- 실제 iPhone 원격 알림은 구현하지 않았다. 잠금화면 알림 재현은 iOS Simulator에서 `simctl push`를 사용한다.
- mock 재현의 캘린더와 사람 탭은 시연용 화면이다. 실제 모드의 사람 탭은 등록한 사람과 관계 기억을 보여 주며, 실제 캘린더는 아직 연결되지 않았다.
