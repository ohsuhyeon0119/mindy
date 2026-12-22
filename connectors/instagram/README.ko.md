# Instagram Chat Downloader 및 DM Export

[English](README.md) | 한국어

이 문서는 저장소에 포함된 Instagram DM 내보내기 확장 프로그램을 설명한다. Mindy의 실제 수집에는 별도의 `reader/` 확장 프로그램과 로컬 receiver를 사용한다. 설정은 [Mindy 실제 연동 안내](../../backend/README.ko.md#선택-사항-실제-대화-수집과-웹-검색)를 참고한다.

Chrome 또는 Firefox에서 기존 Instagram 로그인 세션을 사용해 선택한 대화를 PDF, 일반 텍스트, HTML, CSV, JSON, Markdown으로 내보낼 수 있다. 파일은 브라우저에서 생성된다.

## 기능

| 기능 | 설명 |
| --- | --- |
| 대화 이름 확인 | 추출 전에 숫자 스레드 ID 대신 상대 이름을 보여 준다. |
| 날짜 필터 | 전체, 최근 1일, 7일, 30일 또는 직접 지정한 기간을 선택한다. |
| 요청 속도 조절 | 빠르게 시작하고 요청 제한이 발생하면 속도를 줄인다. |
| 통계 | 발신자별 메시지 수와 응답 시간, 대화 시작 횟수, 메시지 유형을 계산한다. |
| 여섯 가지 형식 | PDF, 텍스트, HTML, CSV, JSON, Markdown으로 저장한다. |
| 공유 링크 | 공유된 게시물, 릴스, 프로필의 링크를 내보낸 파일에 유지한다. |
| 로컬 처리 | 개발자에게 계정이나 대화 내용을 전송하지 않는다. |

## 화면

| 대화 선택 | 날짜 필터 |
| --- | --- |
| ![DM을 열고 추출 선택](https://raw.githubusercontent.com/rohanbalkondekar/instagram-dm-extractor/main/screenshots/screenshot-ready.png) | ![사용자 지정 날짜 선택](https://raw.githubusercontent.com/rohanbalkondekar/instagram-dm-extractor/main/screenshots/screenshot-datefilter.png) |
| 추출 진행 | 통계와 저장 |
| ![추출 진행 상황](https://raw.githubusercontent.com/rohanbalkondekar/instagram-dm-extractor/main/screenshots/screenshot-extracting.png) | ![대화 통계와 내보내기](https://raw.githubusercontent.com/rohanbalkondekar/instagram-dm-extractor/main/screenshots/screenshot-complete.png) |

화면 이미지는 원본 확장 프로그램 저장소에서 제공한다.

## 개발용 설치

Chrome 또는 Chromium:

1. 저장소를 복제한다.
2. `chrome://extensions`에서 개발자 모드를 켠다.
3. 압축해제된 확장 프로그램 로드에서 `extension/` 폴더를 선택한다.

Firefox:

1. `about:debugging#/runtime/this-firefox`를 연다.
2. 임시 부가 기능 로드에서 `extension/manifest.json`을 선택한다.

배포판은 [Chrome Web Store](https://chromewebstore.google.com/detail/instagram-dm-chat-extract/emfaleblgmheiblldkceadiokffhgcje), [Firefox Add-ons](https://addons.mozilla.org/en-US/firefox/addon/instagram-dm-chat-extractor/), [GitHub Releases](https://github.com/rohanbalkondekar/instagram-dm-extractor/releases/latest)에서 확인할 수 있다.

## 사용

1. [instagram.com](https://www.instagram.com)에 로그인해 DM 대화를 연다.
2. 확장 프로그램 아이콘을 누른다.
3. 날짜 범위를 고르고 `Extract Messages`를 누른다.
4. 원하는 형식으로 저장한다.

## 동작 방식과 개인정보

Instagram 웹 앱에서 사용하는 DM API인 `/api/v1/direct_v2/threads/`를 기존 로그인 세션으로 호출한다. 메시지를 페이지 단위로 읽고 여러 메시지 유형을 처리해 브라우저에서 내보낸다. 개발자에게 계정이나 대화 데이터를 보내지 않는다.

내보낸 HTML이나 PDF를 열면 Meta 호스트 또는 Giphy에서 메시지의 미디어를 요청할 수 있다. 데이터 종류, PDF 임시 저장, 보관 기간, 권한과 Limited Use 조건은 [개인정보 처리방침](docs/PRIVACY.ko.md)을 참고한다.

## 라이선스

[MIT](LICENSE)
