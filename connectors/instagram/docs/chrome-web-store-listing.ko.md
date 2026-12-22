# Chrome Web Store 등록 문구

[English](chrome-web-store-listing.md) | 한국어

## 이름

Instagram Chat Downloader & DM Export

## 요약

Instagram 대화 하나를 브라우저에서 생성한 파일로 내보낸다.

## 설명

본인 계정의 DM 대화 하나를 PDF, 일반 텍스트, HTML, CSV, JSON 또는 Markdown으로 저장한다. 날짜 범위를 고른 뒤 메시지를 추출해 컴퓨터에 보관할 수 있다. 발신자별 메시지 수, 날짜 범위, 응답 시간, 메시지 유형 등 로컬 통계도 제공한다.

데이터 처리:

- 확장 프로그램은 `https://www.instagram.com/*`에서만 실행된다.
- 자사 세션 쿠키 두 개를 사용해 사이트의 HTTPS API에 메시지를 요청한다.
- 메시지, 사용자 이름, 타임스탬프, 반응, 링크, 미디어 URL을 브라우저에서 처리한다.
- PDF 처리 중 대기 중인 내보내기 하나를 `chrome.storage.local`에 보관하고 인쇄 페이지가 읽은 뒤 삭제한다.
- 개발자는 대화 데이터나 분석 데이터를 받지 않는다.
- HTML 또는 PDF 파일을 열 때 Meta 호스트나 Giphy에 메시지 미디어를 요청할 수 있다.
- 팝업과 내보낸 HTML에는 관련 확장 프로그램의 Chrome Web Store 페이지로 가는 선택 링크가 있다. 이 링크는 아무것도 설치하지 않으며 내보내기에 영향을 주지 않는다.

사용 순서:

1. 지원 사이트에 로그인하고 DM 대화를 연다.
2. 확장 프로그램 아이콘을 선택한다.
3. 날짜 범위를 고르고 `Extract Messages`를 선택한다.
4. 내보낼 형식을 고른다.

소스와 개인정보 처리방침: https://github.com/rohanbalkondekar/instagram-dm-extractor

이 독립 확장 프로그램은 Meta와 제휴하거나 Meta의 보증 또는 후원을 받지 않는다.

## 변경 사항

v2.4.2: 데이터 처리 고지를 수정하고 권한을 축소했으며 등록 문구의 중복을 줄이고 릴리스 ZIP을 재현 가능하게 만들었다. 내보내기 기능은 변경되지 않았다.
