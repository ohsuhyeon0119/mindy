# Instagram DM Chat Extractor v2 설계 및 요구사항

[English](design-doc.md) | 한국어

이 문서는 포함된 기존 DM 내보내기 확장 프로그램의 설계 이력이다. Mindy의 `reader/` 수집 설정은 [백엔드 안내](../../../backend/README.ko.md#선택-사항-실제-대화-수집과-웹-검색)를 참고한다.

## 배경

확장 프로그램은 Instagram DM을 추출해 JSON과 Markdown으로 내려받는다. v1은 동작하지만 숫자 스레드 ID를 표시하고, 날짜 필터가 없으며, 추출 후 통계가 제한적이다. v2는 대화 이름, 기간 필터와 통계를 추가한다.

## 기능 1: 추출 전 대화 이름 표시

팝업에서 사용자가 어떤 대화를 추출하는지 바로 알 수 있도록 한다.

- R1.1: 추출 전에 `threadInfo.thread_title` 또는 `users[].username`에서 확인한 이름을 표시한다.
- R1.2: API 응답 전에는 `Loading...`을 표시하고, 응답 후 실제 이름으로 바꾼다.
- R1.3: `Thread:` 접두사 없이 `<strong>name</strong>`으로 표시한다.

`extractor.js`의 `fetchThreadInfo(rawThreadId, csrftoken)`는 `limit=1` API 요청으로 메타데이터를 읽는다. `content.js`의 `FETCH_THREAD_INFO` 핸들러는 비동기 `sendResponse`를 위해 `onMessage`에서 반드시 `true`를 반환한다. 다른 핸들러는 `false`를 반환한다. `popup.js`는 `checkPage()` 결과가 idle이고 `chatTitle`이 없으면 조회 요청을 보낸 뒤 이름을 갱신한다.

| 파일 | 변경 |
| --- | --- |
| `content/extractor.js` | `fetchThreadInfo()` 추가 및 export |
| `content/content.js` | `true`를 반환하는 비동기 `FETCH_THREAD_INFO` 핸들러 추가 |
| `popup/popup.js` | idle 상태에서 이름 비동기 조회, `Thread:` 없는 `setThreadInfo()` |

## 기능 2: 날짜 범위 필터

긴 대화 전체를 추출하지 않고 필요한 기간만 선택한다.

- R2.1: 전체, 최근 1일, 7일, 30일 또는 날짜 선택기로 직접 기간을 정한다.
- R2.2: API 페이지가 시작일보다 오래되면 조회를 조기 종료한다.
- R2.3: 클라이언트 필터는 `startUnix <= timestampUnix <= endUnix`인 메시지만 남긴다.
- R2.4: JSON과 Markdown 파일에도 필터를 통과한 메시지만 포함한다.
- R2.5: 전체가 아닐 수 있으므로 버튼에 `Extract Messages`를 표시한다.

API 페이지와 각 페이지 항목은 최신순이다. 원본 `item.timestamp` 단위는 마이크로초이며 `parseMessage()`는 초 단위 `timestampUnix`로 변환한다. `extractor.js`의 조기 종료는 원본 값을 1,000,000으로 나누어 확인하고, `content.js`의 클라이언트 필터는 변환된 초 단위를 쓴다.

팝업의 `computeDateFilter()`는 초 단위 `{ startUnix, endUnix }`를 반환한다. 팝업은 `START_EXTRACTION`과 함께 `dateFilter`를 보낸다. `fetchAllMessages()`는 페이지마다 가장 오래된 항목을 확인해 조기 종료하며, 파싱 후 메시지 순서를 뒤집고 다시 범위를 필터링한다.

| 파일 | 변경 |
| --- | --- |
| `popup/popup.html` | `#ready` 안에 기간 선택과 사용자 지정 날짜 입력 추가 |
| `popup/popup.css` | `.date-filter`, `.date-select`, `.custom-date-range`, `.date-input-row` 스타일 추가 |
| `popup/popup.js` | DOM 참조, 변경 리스너, `computeDateFilter()`, 필터 전달 |
| `content/content.js` | `msg.dateFilter` 전달과 클라이언트 필터 적용 |
| `content/extractor.js` | `fetchAllMessages(..., dateFilter)`와 조기 종료 |

## 기능 3: 추출 통계

- R3.1~R3.2: 추출 후 접을 수 있는 패널에 소요 시간과 날짜 범위를 표시한다.
- R3.3: 일평균은 `messageCount / ((newestUnix - oldestUnix) / 86400)`으로 계산한다.
- R3.4: 발신자별 메시지 수를 계산한다.
- R3.5: 이전 메시지와 4시간 이상 간격이 난 뒤 시작한 사람을 센다. 첫 메시지도 대화 시작으로 센다.
- R3.6: 발신자가 바뀔 때의 간격으로 발신자별 평균 응답 시간을 구하며 24시간 초과 간격은 제외한다.
- R3.7: text, media, story_share 등 유형별 수를 표시한다.

`content/stats.js`의 `ChatStats.computeStats(messages, durationText)`가 `perSender`, `typeBreakdown`, `avgPerDay`, `initiations`, `responseTime`을 계산한다. `content.js`는 기존 인라인 통계 대신 필터된 메시지로 이 함수를 호출한다. 팝업에는 하위 섹션을 가진 접이식 패널을 추가한다.

| 파일 | 변경 |
| --- | --- |
| `content/stats.js` | `ChatStats.computeStats()`와 `formatDuration()` 추가 |
| `manifest.json` | `content.js`보다 앞에 `content/stats.js` 추가 |
| `content/content.js` | `ChatStats.computeStats()` 사용 |
| `popup/popup.html` | 접이식 통계 패널과 하위 섹션 추가 |
| `popup/popup.css` | `.stats-header`, `.chevron`, `.stats-body`, `.stats-sub-header`, `.stats-sub-row` 추가 |
| `popup/popup.js` | 참조와 토글 리스너, `renderSubSection()`, `showStats()`, fallback 주입 목록 갱신 |

## 기능 4: 화면 정리

- R4.1: 대화 이름을 `Thread:` 없이 굵게 표시한다.
- R4.2: 날짜 선택기를 간결하게 배치한다.
- R4.3: 통계 패널은 추출 후 기본으로 펼치고 접을 수 있게 한다.
- R4.4: 버튼에 `Extract Messages`를 표시한다.

## 구조와 메시지 흐름

```text
extension/
  content/
    parser.js       메시지 파싱
    markdown.js     JSON을 Markdown으로 변환
    downloader.js   Blob 기반 다운로드
    stats.js        대화 통계
    extractor.js    API 호출, 페이지 이동, 대화 이름 및 날짜 필터
    content.js      추출 흐름과 메시지 핸들러
  popup/
    popup.html      UI
    popup.css       스타일
    popup.js        팝업, 필터, 통계, 이름 표시
  manifest.json     content script 등록
  background.js     백그라운드 처리
```

팝업은 `CHECK_PAGE`로 상태와 스레드 ID를 확인하고 `FETCH_THREAD_INFO`로 이름을 비동기 조회한다. `START_EXTRACTION`에 필터를 담아 보내면 content script가 스레드 ID를 확인하고 `fetchAllMessages()`를 호출한다. 추출 진행 상태는 `PROGRESS`로 전달한다. 이후 파싱, 날짜 필터, `ChatStats.computeStats()`를 거쳐 `COMPLETE`와 통계를 반환한다. 상세 메시지 흐름 그림은 [영문 원문](design-doc.md#message-flow)에 있다.

핵심 제약은 `FETCH_THREAD_INFO`의 비동기 `return true`, 원본 마이크로초와 변환된 초의 구분, `stats.js`를 `content.js`보다 먼저 로드하는 순서, 추출 후 기본으로 펼쳐지는 접이식 통계 패널이다.

## 검증 항목

### V1: 대화 이름

- [ ] 확장 프로그램을 다시 불러와 DM을 열면 약 1초 안에 숫자 ID 대신 상대 이름이 표시된다.
- [ ] 다른 대화로 이동하면 상태가 초기화되고 새 이름이 표시된다.

### V2: 날짜 필터

- [ ] 전체 메시지를 추출한다.
- [ ] 최근 7일과 1일을 각각 선택해 해당 기간의 메시지만 나오는지 확인한다. 긴 대화에서는 7일 필터가 전체 추출보다 빨라야 한다.
- [ ] 사용자 지정 날짜 입력과 필터 결과를 확인한다.
- [ ] JSON과 Markdown을 내려받아 필터된 메시지만 들어 있는지 확인한다.

### V3: 통계

- [ ] 소요 시간, 기간, 일평균, 발신자별 메시지 수, 4시간 간격의 대화 시작 횟수, 24시간 초과 간격을 제외한 응답 시간, 메시지 유형별 수가 표시된다.
- [ ] 비어 있지 않은 대화의 값이 NaN이나 부적절한 0이 아닌지 확인한다.

### V4: 화면

- [ ] 대화 이름은 굵고 `Thread:` 접두사가 없다.
- [ ] 통계 제목을 눌러 접고 다시 펼칠 수 있다.
- [ ] 버튼에 `Extract Messages`가 표시되고, 사용자 지정 기간 선택 시 날짜 입력이 나타난다.

### V5: 회귀

- [ ] 전체 메시지 추출과 JSON 및 Markdown 다운로드가 정상 동작한다.
- [ ] DM 페이지가 아니거나 인증 오류가 발생할 때 오류가 표시된다.
- [ ] 대화 간 이동 시 상태가 초기화된다.

### V6: 코드 무결성

- [ ] `manifest.json`의 content script와 `popup.js` fallback 주입 목록에서 `stats.js`가 `content.js`보다 먼저 로드된다. fallback 순서는 parser, markdown, downloader, stats, extractor, content다.
- [ ] `FETCH_THREAD_INFO`가 `true`를 반환하고 `fetchAllMessages`가 네 번째 인자로 `dateFilter`를 받는다.
- [ ] 조기 종료는 `items[items.length - 1].timestamp / 1_000_000`을 확인하고, 클라이언트 필터는 초 단위인 `m.timestampUnix`를 확인한다.

## v2.1 수정과 개선

1. 대화 이름 유지: `startExtraction()`에서 `state.chatTitle = null` 초기화를 제거하고, `popup.js`의 `cachedThreadName`을 사용한다. 대화 변경은 `resetIfThreadChanged()`와 `freshState()`가 처리한다. 파싱 후 `jsonData.chatWith`로 갱신한다.
2. 재추출: `Extract Again`이 즉시 추출하는 대신 `showState('ready')`와 캐시된 이름을 표시해 날짜를 다시 고르게 한다. DOM 입력값은 숨김과 표시 사이에 유지된다.
3. 적응형 지연: 고정 600ms 대신 `INITIAL_DELAY=100ms`, 429 발생 시 `BACKOFF_MULTIPLIER=3`, 성공 시 `DECAY_FACTOR=0.8`, 최소 50ms와 최대 10,000ms를 사용한다. `fetchAllMessages()` 시작마다 지연과 429 상태를 초기화한다. 요청 제한이 없는 경우 대기 시간 약 10배 감소를 기대했다.
4. Markdown 통계: `convertToMarkdown(data, stats, replyWindow=2)`와 `formatStatsBlock(stats)`로 메시지 수, 일평균, 소요 시간, 발신자별 수, 대화 시작, 응답 시간, 유형별 수를 `## Metadata`에 넣는다. `content.js`에서 Markdown 변환 전에 통계를 계산한다.
5. 시간 오버플로: `formatDuration()`의 세 분기에서 `Math.round`를 `Math.floor`로 바꿔 `1h 60m`이나 `60s`를 방지한다.
6. 일평균 0: `stats.avgPerDay || '?'` 대신 `stats.avgPerDay ?? '?'`를 사용해 0이 `?`로 표시되지 않게 한다.
7. 역순 날짜: 시작일이 종료일보다 늦으면 계산된 타임스탬프가 아닌 날짜 문자열을 교환해 하루의 시작과 끝 경계를 유지한다.

변경 파일은 `content/stats.js`, `content/extractor.js`, `content/content.js`, `content/markdown.js`, `popup/popup.js`다. 각 변경의 상세 표와 Metadata 예시는 [영문 원문](design-doc.md#v21-files-changed)에 있다.

### V7: v2.1 검증

- [ ] DM 팝업에서 `Loading...` 이후 이름이 표시되고 추출 중에도 숫자 ID로 바뀌지 않는다.
- [ ] `Extract Again`이 날짜 선택 화면으로 돌아가며 새 기간으로 추출할 수 있다.
- [ ] 500개 이상 메시지의 대기 시간이 이전보다 짧다.
- [ ] Markdown 파일 상단에 통계 Metadata가 포함된다.
- [ ] 시작일이 종료일보다 늦어도 교환해 처리한다.
- [ ] 단일 메시지의 `avgPerDay`가 `?` 대신 `0`으로 표시되고 시간 표기에 `60s`, `60m`, `1h 60m`이 없다.
