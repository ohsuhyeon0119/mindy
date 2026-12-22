# Mindy backend

[English](README.md) | 한국어

관계를 챙기는 개인 에이전트 Mindy 의 에이전트 런타임입니다. Deep Agent 네 개(Human Modeling, Proposal & Decision, Web Monitoring, Chat Supervisor)가 SQLite 이벤트 버스를 사이에 두고 비동기로 협업합니다. 전체 구조 그림은 `../docs/architecture/mindy-architecture.png`에 있습니다.

## 실행

```bash
uv sync                       # Python 3.13, 의존성 설치
.venv/bin/python -m pytest -q # 규칙 기반 부품 (모델 호출 없음)
.venv/bin/python -m mindy.harness.run scenarios/date_course.yaml
```

API 키는 저장소 루트의 `../.env` 에서 읽습니다(`OPEN_API_KEY`, 추적을 쓰면 `LANG_API_KEY`). 시나리오 결과는 `data/runs/<이름>/report.md` 에 남고, 실행할 때마다 그 폴더를 비우고 시작합니다.

## 시나리오

| 파일 | 흐름 |
| --- | --- |
| `scenarios/date_course.yaml` | 기다리던 공연: 감시 → 그날 계획 제안 → 사용자에게 맞춰 수정 → 승인 → 예약 |
| `scenarios/result_checkin.yaml` | 결과 뒤 안부: 챙기지 않은 친구에게는 제안, 이미 챙긴 친구에게는 침묵 |
| `scenarios/birthday_gift.yaml` | 사용자가 본 스토리에서 관심사를 읽어 생일 선물 후보 마련 |
| `scenarios/family_call.yaml`, `family_call_done.yaml` | 하겠다고 한 연락을 통화 기록으로 확인. 이미 했으면 침묵 |
| `scenarios/correction.yaml` | 대화로 정정: 기억 → 제안 취소와 감시 종료 |
| `scenarios/person_growth.yaml` | 사람 문서가 시간에 걸쳐 자라는지 |

시나리오마다의 상황과 확인하는 것은 `scenarios/README.ko.md` 에 있습니다. 예전 시나리오는 `scenarios/archive/` 에 있습니다.

같은 시나리오를 동시에 두 번 돌리면 실행 폴더(`data/runs/<이름>`)가 겹쳐 결과가 섞입니다. 한 번에 하나씩 돌립니다.

시나리오에는 바깥에서 일어난 일(메시지, 시간, 공고, 사용자의 말과 승인)만 적습니다. 에이전트의 결과는 주입하지 않고, 기대는 저장소 상태로 대조합니다.

## 무엇을 어디서 바꾸나

| 바꾸려는 것 | 파일 |
| --- | --- |
| 주기, 한도, 알림 시간, 대기 시간 같은 수치 | `config/mindy.toml` |
| 에이전트의 도구, 구독 이벤트, 모델, 동시 실행, 서브에이전트 | `config/agents.toml` |
| 메시지 수집, 웹 검색, 예약, 캘린더, 알림 설정 | `config/adapters.toml` |
| 모든 에이전트가 지킬 원칙 | `prompts/charter.md` |
| 사용자가 읽는 글의 말투, 길이, 표기 | `prompts/voice.md`, 길이 한도는 `config/mindy.toml` 의 `[voice]` |
| 대화 중 진행 표시에 보일 말 | `config/mindy.toml` 의 `[chat.progress]` |
| 검색 출처의 표시 이름과 주소 형식 | `config/adapters.toml` 의 `label`, `url_template` |
| 에이전트 하나의 역할과 일하는 순서 | `prompts/agents/*.md`, `prompts/subagents/*.md` |
| 상황별 절차 | `skills/<에이전트>/<이름>/SKILL.md` (`{{hints.이름}}` 은 `mindy.toml` 의 값) |

지침과 스킬은 특정 시나리오가 아니라 상황의 종류로 씁니다. 예시가 필요하면 형식만 보이고, 검증 시나리오의 내용을 옮겨 적지 않습니다.

## 사람 문서

Human Modeling 이 쓰는 사람 문서(`memory/people/<id>.md`)는 관계, 이 사람(처지 / 마음 쓰는 것 / 사람됨), 지켜보는 것, 중요한 날, 최근 사건, 함께 하기로 한 것으로 나뉩니다. 형식은 `skills/human_modeling/wiki-writing/SKILL.md` 에 있습니다.

- 사람을 세 층으로 나눈 것은 McAdams(1995)의 성격 세 수준을 따랐습니다. 성향(사람됨)은 여러 번 봐야 알 수 있는 층이라 가장 늦게 채웁니다.
- 관계의 세기는 Gilbert & Karahalios(2009)의 유대 강도 지표처럼 셀 수 있는 것(연락한 날, 통화, 먼저 연락한 쪽)을 모델이 아니라 `get_person` 이 기록에서 계산해 줍니다.
- 그 사람이 직접 말한 것은 바로 적고, 한 번 본 모습은 "지켜보는 것"에 날짜와 함께 둡니다. 서로 다른 날이 `config/mindy.toml` 의 `trait_min_observations` 만큼 쌓이면 `stores/wiki.py` 의 `tidy` 가 `(추정)` 을 붙여 "사람됨"으로 옮깁니다. "지켜보는 것"은 제안의 근거로 쓰지 않습니다.

## 구조

```
mindy/
  core/      버스, 런타임, 스케줄러, 수집기, 알림 정책
  stores/    사람, 원문, 제안, Watch·Check, Wiki
  agents/    도구, 미들웨어, 결과 형식, factory(선언 → create_deep_agent), 이벤트 처리기
  ports/     바깥 부품의 인터페이스
  adapters/  검증용 가상 세계와 큐. 실제 어댑터를 여기에 더하고 registry 에 등록
  privacy/   가명 처리
  harness/   가상 시계와 시나리오 실행
```

새 에이전트는 `prompts/agents/` 에 역할을 쓰고 `config/agents.toml` 에 선언을 더합니다. 새 도구는 `mindy/agents/tools.py` 에 등록한 뒤 선언의 `tools` 에 이름을 넣습니다.

## 사용자에게 보이는 글

- 말투·날짜·금액·근거 표기의 기준은 `prompts/voice.md` 한 곳에 있다. `config/agents.toml` 에서 `user_facing = true` 인 에이전트에게만 붙는다.
- `mindy/agents/voice.py` 가 규칙으로 막는다. 제안과 알림, 대화의 답에 내부 ID·내부 용어·기계식 날짜·쉼표 없는 금액·틀린 요일이 있거나 길이 한도를 넘으면 저장하지 않고 고치게 한다.
- 말투 지침은 글쓰기에만 해당한다. 무엇을 제안할지는 역할 지침과 스킬이 정한다.
- 사용자의 이름은 가명 `p_me` 로만 모델에 가고, 보일 때 바뀐다.
- 도구가 제안의 `evidence_refs`를 출처(`body.sources`)로 변환한다. 대화에는 발화자와 시각을, 웹 자료에는 출처 이름과 글 제목, 주소, 확인 시각을 붙인다. 출처 이름과 주소 형식은 `config/adapters.toml`의 `label`과 `url_template`에서 설정한다.

## iOS 앱과 함께 돌리기

```bash
.venv/bin/python -m mindy.harness.console 8765      # 웹 조작판: http://127.0.0.1:8765
xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8765
xcrun simctl launch booted com.example.mocktalk -mockServer http://127.0.0.1:8765 -room jieun
```

시뮬레이터의 잠금화면에도 Mindy 알림을 표시하려면 앱에서 알림 권한을 허용하고, 콘솔을 아래처럼 실행합니다. 백엔드의 알림 정책이 발송하기로 결정한 알림만 시뮬레이터의 Mindy 앱에 전달합니다. 알림을 누르면 해당 제안이 열립니다.

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer MINDY_SIMULATOR_PUSH=1 \
  .venv/bin/python -m mindy.harness.console 8765
```

기본 설정은 잠금화면에 `새 제안이 있습니다`처럼 개인 정보를 숨긴 문구만 표시합니다. 시연에서 제안 제목과 본문을 공개하려면 위 명령에 `MINDY_SIMULATOR_PUSH_SHOW_DETAILS=1`을 추가합니다. 이 기능은 `xcrun simctl push`를 사용하는 시뮬레이터 전용 경로입니다. 실제 iPhone의 원격 알림은 APNs 등록과 서버 전송 구성이 필요하며 아직 구현하지 않았습니다. 알림 권한이 거절되어 있으면 iOS 설정에서 Mindy의 알림을 다시 허용해야 합니다.

앱이 서버에서 받는 것과 보내는 것:

| 경로 | 내용 |
| --- | --- |
| `GET /api/app` | Mindy 앱의 상태: 제안(출처 포함), 알림, 대화, 승인 요청, 예약, 캘린더, 진행 단계, 이름 |
| `POST /api/act` | 사용자의 말, 승인·거절, 이름, 시계 이동, 공고 게시 |
| `GET /control/state`, `POST /control/message` | MockTalk 의 대화방 상태와 보낸 메시지 |
| `POST /api/remote`, `GET /api/remote/<앱>` | 시연용 조작 명령 대기열. 앱이 받아 가서 입력과 버튼 누르기를 재연한다 |

`/api/app` 의 `stream` 은 쓰고 있는 답의 지금까지 글자입니다. 앱은 답을 기다리는 동안 점 세 개를 보이다가 글자가 오면 이어 붙여 보여 줍니다.

서버는 127.0.0.1 에서만 받습니다. Mindy 앱은 연결된 상태에서 이름을 모르면 첫 화면에서 묻습니다. mock 재현에서 앱의 캘린더·사람 탭은 시연용 화면이며 서버 상태를 따르지 않습니다. 실제 모드의 사람 탭은 등록한 사람과 관계 기억을 보여 줍니다.

## 선택 사항: 실제 대화 수집과 웹 검색

기본값은 mock 메시지와 mock 웹 데이터다. 시나리오 실행기와 재현 콘솔은 실제 어댑터 환경 변수가 켜져 있어도 mock만 사용한다. 아래 설정은 mock 재현 환경과 별도로 실행한다. 사용자가 수집 대상을 직접 지정하며, 실제 파일과 개인 설정은 저장소에 포함하지 않는다.

1. 카카오톡 커넥터에서 허용된 1:1 대화의 읽기 결과를 `connectors/kakao/home/data/<별칭>.jsonl`에 저장한다. 기본적으로 Mindy는 저장된 파일만 읽는다. 선택적으로 `refresh_command`에 기존 카카오톡 커넥터의 절대 경로를 지정하면 매핑한 방에 대해 일정 간격으로 읽기를 요청한다. 이때 기존 커넥터의 읽기 전용 및 읽지 않은 방 검사에 따른다. 메시지 전송은 하지 않는다.
2. Instagram Reader와 로컬 receiver가 저장한 `home/dm/<대화 ID>.json` 및 `home/stories/<사용자>/`를 준비한다. Reader는 사용자가 이미 읽은 대화와 본 스토리를 대상으로 한다. 두 커넥터의 설정과 작동은 각각 `../connectors/kakao/README.ko.md`, `../connectors/instagram/reader/`를 참고한다.
3. `python -m mindy.live setup`을 실행해 사용할 소스, 저장 경로와 대상 사람을 입력한다. 이 단계는 `config/adapters.local.toml`을 만든다. 기존 설정은 덮어쓰지 않는다. 한 사람에게 `p_`로 시작하는 ID를 지정하고 각 방과 스토리를 그 ID에 연결한다. 설정 파일을 직접 편집할 때는 `config/adapters.local.example.toml`을 참고한다. 이 파일에는 개인 식별자가 들어갈 수 있어 Git에 포함하지 않는다.
4. `python -m mindy.live serve`를 실행한다. 등록한 사람과 매핑한 파일만 수집하고 실제 시계로 동작한다. 서버 주소는 기본적으로 `http://127.0.0.1:8766`이다. iOS Simulator에는 앱을 설치한 뒤 `xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8766`으로 연결한다. 이 서버와 데이터는 mock 시나리오의 `data/runs/console`과 분리된 `data/live`를 사용한다. 실제 데이터는 모델로 전송될 수 있고 API 비용이 발생한다.

Instagram 설정: `cd ../connectors/instagram && npm run receiver`로 로컬 receiver를 실행한다. Chrome의 확장 프로그램 관리 화면에서 개발자 모드를 켜고 `reader/`를 압축해제된 확장 프로그램으로 설치한다. 로그인된 Instagram 탭을 열고 Reader에서 동기화하면 `home/dm/`과 `home/stories/`에 수집 파일이 저장된다. 사용할 DM 파일의 숫자 ID와 스토리 사용자 이름을 위 설정에 입력한다. Reader는 계정에서 이미 읽은 대화와 본 스토리를 대상으로 동기화하며, Mindy에 매핑하지 않은 항목도 커넥터의 로컬 폴더에 저장할 수 있다. Mindy 백엔드는 설정에서 지정한 항목만 읽는다. 계정과 사이트 상태에 따라 수집이 실패할 수 있다.

시뮬레이터 잠금화면 알림이 필요하면 앱에서 알림 권한을 허용한 뒤 `MINDY_SIMULATOR_PUSH=1 python -m mindy.live serve`로 서버를 실행한다. 기본 잠금화면 문구는 내용을 숨긴다. 실제 iPhone 원격 알림에는 별도의 APNs 구현이 필요하다.

실제 모드에서는 mock 웹 데이터와 가상 예약, 가상 캘린더를 사용하지 않는다. 실제 웹 검색은 설정한 경우에만 사용한다. 실제 예약과 캘린더 연동은 미구현이므로 서버가 예약을 성공한 것처럼 표시하지 않는다. 실제 모드의 메신저 버튼은 연결된 카카오톡 또는 Instagram 앱을 여는 기능이다. 특정 대화방으로 이동하거나 메시지를 보내지는 않는다. 앱 설치 및 URL 지원 여부에 따라 직접 앱을 열어야 할 수 있다. 사람과 관계 기억은 앱의 사람 탭에서 볼 수 있으며, 실제 캘린더는 연결되지 않았다고 표시한다.

카카오톡 원문에 날짜가 없거나 Instagram DM에 정확한 발화 시각이 없으면 파일의 관찰 시각을 기록하고 과거 수집분으로 표시한다. 에이전트에 표시할 때도 발화 시각을 확인하지 못했다고 밝히며, 마지막 연락 시각과 기간별 조회에서는 제외한다. 이미 저장한 메시지는 고정 ID로 다시 넣지 않는다. 화면에서 식별할 수 없는 발신자는 건너뛴다. 각 커넥터가 보존한 범위 밖의 대화까지 완전하게 수집한다는 뜻은 아니다. 현재 매핑은 1:1 대화를 전제로 한다.

`browser` 어댑터는 Playwright Chromium으로 사용자가 지정한 웹사이트의 검색 페이지를 열고 검색 결과와 원문을 읽는다. 검색어가 포함된 주소로 이동하거나, 검색창에 입력하고 버튼을 누르는 방식을 지원한다. 설정에서 허용한 origin과 GET/HEAD 요청만 통과시키며 새 브라우저 세션을 사용한다. 사용 전 `uv run playwright install chromium`으로 브라우저를 설치하고, 사이트에 맞는 주소와 CSS 선택자를 설정한다. 웹사이트의 로그인, 검색 구조 변경이나 자동화 제한에 따라 별도 설정과 검증이 필요하다.

실제 메시지와 사진을 연결하면 선택된 데이터가 에이전트의 모델 호출과 설정된 LangSmith 기록에 포함될 수 있다. 스토리 이미지 분석이 켜져 있으면 이미지도 설정된 모델로 전송한다. 실제 데이터로 실행할 때는 연결 범위와 추적 설정을 확인한다.

실제 웹 검색 어댑터는 읽기 용도다. 실제 예매처 조작이나 결제 어댑터는 구현하지 않았다. 기본 시연의 예약, 캘린더와 브라우저 내 선택 과정은 mock 환경의 결과를 보여 준다.
