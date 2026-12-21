<div align="center">

# Mindy

**사람이 사람을 더 잘 챙기도록 도와주는 에이전트, Mindy.**

[English](README.md) | 한국어

[개요](#개요) | [아키텍처](#아키텍처) | [시작하기](#시작하기) | [재현](#재현) | [실행 기록](#실행-기록)

</div>

![대화에서 관심사를 발견하고 기회를 살펴 행동을 제안하는 Mindy](docs/images/mindy-concept.png)

## 개요

Mindy는 관계의 맥락에서 필요한 행동의 순간을 발견하고, 사용자가 직접 실천할 수 있도록 다음 단계를 준비하고 제안하는 개인 에이전트다.

<table>
<tr>
<td width="52%">
<p>예를 들어 친구가 좋아하는 가수의 공연에 가고 싶다고 말하면, Mindy는 그 관심사를 기억하고 관련 공고를 살핀다. 공연 소식이 나오면 일정과 주변 식당을 찾아 함께 가자는 제안을 준비한다.</p>
<p>사용자가 취향을 알려 주거나 친구와 대화를 나누면 제안을 조정한다. 이미 챙긴 일인지 확인해 개입하지 않기도 한다. 상대와의 대화와 결정은 사용자가 직접 하고, 예약은 승인을 기다린다.</p>
<p><em>화면은 가상 인물과 가상 데이터를 사용한 시연 장면이다.</em></p>
</td>
<td width="48%" align="center"><img src="docs/images/mindy-app-overview.png" alt="Mindy 홈 카드와 제안 상세 화면" width="440"></td>
</tr>
</table>

LangChain Personal Agent Hackathon 참가작이며 팀명은 지구최강에이전트다.

시연 영상: <!-- YouTube 링크를 여기에 추가 -->

## 어떤 문제를 푸는가

가까운 사람이 지나가듯 말한 관심사나 중요한 일을 기억하고 싶어도 모든 대화와 일정을 일일이 확인하기는 어렵다. 기억하더라도 언제 다시 말을 꺼내고 무엇을 준비해야 할지 막막할 수 있다.

Mindy는 사용자가 허용한 대화와 스토리에서 관계에 필요한 맥락을 기억하고, 이어지는 소식이나 시간이 행동할 만한 계기인지 살핀다. 필요한 정보를 찾아 제안하고, 사용자가 직접 관계를 이어 갈 수 있도록 준비를 돕는다.

| Mindy 사용 전 | Mindy 사용 후 |
| --- | --- |
| 대화에서 들은 관심사를 기억하고 관련 소식을 직접 찾아야 한다. | 필요한 맥락을 기억하고 관련 소식이 나왔을 때 알려 준다. |
| 누구에게 언제 말을 꺼낼지, 무엇을 준비할지 다시 생각해야 한다. | 상대와의 이력에 맞는 제안과 바로 살펴볼 수 있는 후보를 준비한다. |
| 상황이 바뀌면 기존에 생각한 계획을 다시 맞춰야 한다. | 사용자의 선호와 새 대화를 반영해 진행 중인 제안을 갱신한다. |

## 앱 화면

아래 이미지는 가상 인물과 가상 데이터를 사용한 앱 시연 화면이다. 아래의 최종 실행 기록은 이 화면과 별도로 실행했다.

| 대화에서 관심사 발견 | 공연 제안 | 제안의 근거 | 승인 대기 |
| --- | --- | --- | --- |
| ![공연 이야기를 나누는 대화](docs/screenshots/conversation.png) | ![공연 제안](docs/screenshots/proposal.png) | ![제안의 근거](docs/screenshots/rationale.png) | ![예약 승인 요청](docs/screenshots/approval.png) |

| 친구가 본 스토리 | 생일 선물 제안 | 결과 후 안부 제안 |
| --- | --- | --- |
| ![사용자가 본 친구의 스토리](docs/screenshots/story.png) | ![생일 선물 후보](docs/screenshots/birthday.png) | ![친구의 결과를 챙기는 제안](docs/screenshots/checkin.png) |

## 아키텍처

![Mindy 아키텍처](docs/architecture/mindy-architecture.png)

1. 수집: 허용된 대화, 사용자가 본 스토리, 일정과 외부 정보에서 변화가 들어온다. 재현 환경에서는 이를 가상 소스와 가상 시계로 제공한다.
2. 관계 기억: Human Modeling Agent가 원문을 읽고 사람의 취향, 최근 사건, 함께 하기로 한 일 등을 출처와 함께 관계 기억 Wiki에 갱신한다.
3. 판단과 조사: Proposal Agent가 기억과 현재 상황을 보고 제안, 재평가 예약, 감시 또는 침묵 중에서 판단한다. Web Monitoring Agent는 필요한 외부 소식을 확인한다.
4. 조정과 실행: Chat Supervisor Agent가 사용자의 질문과 선호 변경을 다룬다. 친구와의 새로운 대화도 제안에 반영한다. 예약은 승인 전에 멈춘다.

각 에이전트는 필요한 원문이나 이전 상태를 읽기 도구로 확인한다.

| 구성 요소 | 구현 형태 |
| --- | --- |
| 에이전트 | LangChain Deep Agents와 LangGraph, 역할별 도구와 프롬프트 |
| 백엔드 | Python, SQLite 이벤트 버스, 관계 기억 Wiki와 제안 저장소 |
| 앱 | 홈 카드, 제안 세션과 승인 화면을 갖춘 SwiftUI iOS 앱 |
| 재현 환경 | 가상 시계, 시나리오 실행기, mock 소스와 MockTalk 및 MockGram |
| 선택형 커넥터 | 카카오톡과 Instagram 읽기 전용 수집, Playwright 웹 정보원 |

자세한 설정과 에이전트 구성은 [백엔드 안내](backend/README.md)에 있다.

## 시작하기

실제 계정이나 실제 개인정보는 필요 없다. 시나리오 실행기와 재현 콘솔은 셸의 실제 어댑터 설정과 관계없이 mock 소스만 사용한다. 등장인물, 대화, 스토리, 공연, 식당과 예약은 가상 데이터다. 에이전트의 판단은 실제 모델 호출로 이루어지며 API 비용이 발생한다. 모델의 출력은 실행마다 달라질 수 있다.

필요한 환경은 Python 3.13, [uv](https://docs.astral.sh/uv/), OpenAI API 키다. 앱 화면까지 확인하려면 macOS와 Xcode, iOS Simulator가 추가로 필요하다.

```bash
git clone https://github.com/ohsuhyeon0119/mindy.git
cd mindy
```

1. 저장소 루트의 `.env`에 자신의 키를 설정한다. 파일을 공유하거나 저장소에 올리지 않는다.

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
```

입력과 도구 호출, 판단, 기대 조건의 결과는 `backend/data/runs/<시나리오>/report.md`에 생성된다. 같은 시나리오를 다시 시작하면 해당 실행 폴더가 초기화되므로 보관할 결과는 미리 복사한다. 같은 시나리오를 동시에 실행하지 않는다. 시나리오별 단계와 검증 조건은 [시나리오 안내](backend/scenarios/README.md)에 있다.

### iOS 앱에서 단계별로 확인하기

1. 위와 같이 키와 의존성을 준비한 뒤 `backend` 디렉터리에서 다음을 실행한다.

   ```bash
   .venv/bin/python -m mindy.harness.console 8765
   ```

2. 브라우저에서 `http://127.0.0.1:8765`를 열고 시나리오를 선택해 `불러오기`를 누른다. `다음 단계` 또는 `다음 확인까지`로 가상 메시지와 시간, 외부 소식을 진행할 수 있다. 콘솔에서 직접 입력하는 것도 가능하다.
3. Xcode에서 `ios/Mindy/Mindy.xcodeproj`와 `ios/MockTalk/MockTalk.xcodeproj`를 각각 열고 같은 iPhone Simulator에 빌드해 설치한다. 처음 실행된 앱들을 종료한 뒤 터미널에서 서버 주소를 지정해 다시 실행한다. 인자가 없으면 Mindy는 자체 목업 데이터를 사용한다.

   ```bash
   xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8765
   xcrun simctl launch booted com.example.mocktalk -mockServer http://127.0.0.1:8765 -room jieun
   ```

   가상 Instagram 앱의 프로젝트는 `ios/MockGram/MockGram.xcodeproj`다. 사용할 때는 마찬가지로 빌드해 설치하고 `-mockServer http://127.0.0.1:8765` 실행 인자를 설정한다.
4. 시나리오를 진행하면서 Mindy의 홈 카드와 대화, 승인 요청을 확인한다. 잠금화면 알림 설정과 시뮬레이터 실행 명령은 [백엔드의 iOS 실행 안내](backend/README.md#ios-앱과-함께-돌리기)를 참고한다.

이 콘솔은 시나리오를 다시 불러올 때 `backend/data/runs/console`을 초기화한다. 시연의 브라우저 화면은 가상 예약 처리 결과를 재현한 화면이며 실제 예매처에 결제 요청을 보내지 않는다.

## 실행 기록

2026년 12월 22일 가상 입력으로 다시 실행한 결과다. 각 trace에는 해당 에이전트의 입력과 응답, 원문이나 상태를 확인한 도구 호출이 담겨 있다. 시나리오 전체 흐름과 검증 조건은 실행 보고서에서 확인할 수 있다.

| 사례 | 입력과 결과 | 실행 trace |
| --- | --- | --- |
| 안부 제안 | 면접 결과 발표 후 연락이 없어 안부를 제안 | [JSON](docs/validation/2026-12-22/traces/checkin_proposal.json) |
| 중복 제안 방지 | 이미 결과를 묻고 축하한 상대에게 중복 제안하지 않음 | [JSON](docs/validation/2026-12-22/traces/already_contacted_silence.json) |
| 연락 후 정리 | 새 대화를 확인하고 열린 제안을 해결 처리 | [JSON](docs/validation/2026-12-22/traces/contact_resolved.json) |
| 생일 선물 | 생일과 관심사를 바탕으로 선물 후보 제안 | [JSON](docs/validation/2026-12-22/traces/birthday_gift.json) |
| 승인 후 예약 | 공연 예매 승인 후 가상 예약과 일정 등록 | [JSON](docs/validation/2026-12-22/traces/booking_approved.json) |
| 승인 거절 | 전시 예약 승인을 거절해 예약과 일정 등록을 진행하지 않음 | [JSON](docs/validation/2026-12-22/traces/booking_denied.json) |

시나리오별 실행 보고서, 저장 상태, LangSmith 원본과 검증 범위는 [실행 기록 안내](docs/validation/2026-12-22/README.md)에 정리했다. LangSmith 원본 링크에는 해당 워크스페이스의 열람 권한이 필요하지만, 저장소의 JSON은 별도 권한 없이 읽을 수 있다.

## 선택 사항: 실제 데이터 연동

운영진 재현은 위 가상 환경을 사용한다. 별도 선택 설정을 활성화하면 카카오톡 커넥터가 남긴 지정 대화 파일, Instagram 커넥터가 저장한 지정 DM과 사용자가 본 스토리, 허용된 실제 웹 정보원을 사용할 수 있다. 개인 데이터와 계정 설정은 저장소에 포함하지 않는다. 설정과 제약은 [실제 수집 파일과 브라우저 정보원](backend/README.md#선택-사항-실제-수집-파일과-브라우저-정보원)을 참고한다.

실제 데이터 사용은 별도의 선택 설정이 필요하며, mock 재현 콘솔에는 적용되지 않는다. `backend`에서 `uv run python -m mindy.live setup`을 실행하면 수집 소스, 사람과 연결 대상을 설정할 수 있다. 이후 `uv run python -m mindy.live serve`로 실제 데이터 서버를 시작하고 iOS Simulator를 `http://127.0.0.1:8766`에 연결한다. 세부 설정과 커넥터 실행 방법은 위 안내를 참고한다. 실제 웹 어댑터는 Playwright로 허용된 사이트를 열고 검색 및 원문 조회를 수행한다. 공개 웹사이트에서 검색창 입력과 결과 조회를 확인했다. 특정 상용 사이트의 예매와 결제는 구현하거나 검증하지 않았다. 카카오톡은 나와의 채팅을 읽어 백엔드에 수집하는 것까지 확인했다. Instagram은 기존에 저장한 DM과 스토리의 백엔드 수집을 확인했으며 이번 검증에서 계정의 새 데이터를 실시간으로 가져오지는 않았다. 다른 계정과 환경에서는 별도 설정과 확인이 필요하다.

## 디렉터리 구성

```text
backend/       에이전트, 설정, mock 시나리오와 검증 테스트
ios/           Mindy와 MockTalk, MockGram iOS 앱
connectors/    선택형 카카오톡 및 Instagram 수집 커넥터
docs/          아키텍처, 앱 화면과 보관된 실행 기록
```

영상 원본과 중간 산출물, 개인 수집 파일은 이 저장소에 포함하지 않는다.

## 알려진 한계

- 모델은 같은 입력에도 다른 판단을 할 수 있으며, 한 번의 시나리오 통과가 반복 성공을 보장하지 않는다.
- 공연 시나리오 재실행에서 기대 조건 9개는 통과했으나, 두 에이전트 실행에서 최종 응답의 판단 표기와 실행 중 발생한 이벤트가 일치하지 않았다. 생일 시나리오에서는 검색 도구 호출 인자가 한 차례 유효성 검사를 통과하지 못한 뒤 실행이 이어졌다. 실제 이벤트와 오류는 실행 기록에 남겨 두었다.
- 실제 iPhone 원격 알림은 구현하지 않았다. 잠금화면 알림 재현은 iOS Simulator에서 `simctl push`를 사용한다.
- mock 재현의 캘린더와 사람 탭은 시연용 화면이다. 실제 모드의 사람 탭은 등록한 사람과 관계 기억을 보여 주며, 실제 캘린더는 아직 연결되지 않았다.
- 실제 데이터의 수집 범위와 제공되는 시간 정보는 커넥터에 따라 다르며, 불명확한 메시지 시각을 정확한 발화 시각으로 취급하지 않는다.
