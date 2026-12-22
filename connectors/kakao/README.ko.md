# 카카오톡 커넥터 (읽기 전용 강제)

[English](README.md) | 한국어

Thoughtful이 실제 카카오톡에서 메시지를 **읽기만** 하도록 하는 커넥터입니다.
오픈소스 [agent-kakao](https://github.com/seunggabi/agent-kakao) (MIT)를 감싸고,
보내기·수정·삭제·나가기·설정 변경을 네 층으로 막고,
**안 읽은 메시지가 에이전트 때문에 읽음 처리되는 상황을 강제로 차단**합니다.

데모와 제출의 기본 경로는 데모 Messenger와 내보내기 파일 커넥터이며,
이 커넥터는 **개인용 실험 커넥터**입니다. 약관상 자동화는 제한될 수 있고,
위험은 본인 계정이 집니다.

## 동작 방식

- **DB 복호화가 아니라 화면(접근성 API)으로 읽습니다.** 카카오톡 암호화가 바뀌어도
  덜 깨집니다. kakaocli의 로컬 DB 방식은 26.7.0에서 키 유도가 실패했습니다.
- 닫힌 방을 열면 **읽음 처리**될 수 있습니다. 그래서 화면 읽기 명령은 `--live`를
  명시해야만 실행하고, 방을 여는 읽기는 **안읽음 가드**(아래 4층)를 먼저 통과해야
  합니다. 나와의 채팅은 상대가 없어 영향이 없습니다.

## 읽기 전용 강제 (네 층)

| 층 | 수단 | 막는 것 |
|---|---|---|
| 1 | `kakao_connector.py` 명령 허용목록 | write 명령은 호출 자체가 차단됨 |
| 2 | `home/config.json`: `send_enabled=false`, `safe_mode=strict`, `send_any=false` | 보내는 모든 경로가 거부됨. safe_mode는 에이전트가 낮출 수 없음 |
| 3 | 고정 커밋 + 격리 venv + self-update 미사용 | 코드가 바뀌거나 외부로 못 나감 |
| 4 | 안읽음 가드(`OPENING_READS` 명령) | 방을 여는 읽기 전에 `unread --folder 안읽음`(완전 목록)으로 대조해 **안 읽은 방이면 거부**. 목록 확인 자체가 실패하면 **fail-closed**(거부). 이미 열린 방·나와의 채팅만 예외 |

증명: `./kakao verify` — 아무것도 보내지 않고 각 층이 막는지 확인합니다(4층은
안읽음·읽음·확인불가 세 경우를 시뮬레이션으로 증명).

## 설치

```bash
./setup.sh        # 고정 커밋 받기 → venv → 설치 → 잠금 설정 → verify
```

필요 조건: macOS, Python 3.13(uv 권장), 로그인된 카카오톡 Mac 앱,
터미널에 손쉬운 사용(Accessibility) 권한.

## 사용

```bash
./kakao verify                       # 강제 상태 증명
./kakao status                       # 플랫폼·설정·열린 창
./kakao doctor                       # 상태 점검
./kakao folders                      # 대화 목록 폴더(방을 열지 않음)
./kakao allow-room me "<창 제목>"     # 방을 읽기 전용으로 허용목록에 추가(사람이)
./kakao read me --live               # 그 방 읽기(창을 엶)
./kakao search "검색어"               # 저장된 로그 검색(카카오톡 접근 없음)
```

허용 명령은 `./kakao help`로 확인합니다. write 명령은 전부 차단됩니다.

## 저장되는 것

- `home/config.json` — 잠금 설정
- `home/data/` — 읽은 메시지 로그 (**사생활 데이터**, gitignore됨)
- `vendor/`, `.venv/` — 서드파티 소스와 가상환경 (gitignore됨)

저장소에는 래퍼·설정 템플릿·스크립트만 들어갑니다.

## Thoughtful 연동

커넥터는 같은 이벤트 계약으로 백엔드에 넘깁니다:
`source=kakao`, `coverage`(화면 읽기라 "일부"), `observed_at`, `consent_scope`.
백엔드는 출처를 모르고, 데모 Messenger·내보내기 파일 커넥터와 동일하게 처리합니다.
