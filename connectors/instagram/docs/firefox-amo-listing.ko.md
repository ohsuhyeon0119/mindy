# Firefox AMO 등록 문구

[English](firefox-amo-listing.md) | 한국어

[addons.mozilla.org](https://addons.mozilla.org)의 부가 기능 설명 양식에 입력할 값이다. 아래는 영문 원문의 한국어 안내다.

## 이름과 요약

이름: `Instagram Chat Downloader & DM Export`

요약: Instagram 대화 하나를 브라우저에서 생성한 파일로 내보낸다.

## 설명

본인 계정의 DM 대화 하나를 PDF, 텍스트, HTML, CSV, JSON, Markdown으로 저장한다. 대화 상대와 그룹 이름, 기본 및 사용자 지정 날짜 범위, 요청 속도 조절, 로컬 통계, 게시물과 릴스 및 프로필의 공유 링크를 지원한다.

개발자는 계정이나 대화 데이터를 받지 않는다. HTML이나 PDF를 열면 Meta 호스트 또는 Giphy에 미디어를 요청할 수 있다. 팝업과 HTML에는 관련 확장 프로그램의 Chrome Web Store 선택 링크가 포함된다. 소스는 [GitHub](https://github.com/rohanbalkondekar/instagram-dm-extractor)에서 MIT 라이선스로 제공된다.

## 설정

- 실험적 부가 기능: 선택하지 않음.
- 유료 부가 기능: 선택하지 않음.
- 분류: Social & Communication, Download Management.
- 지원 사이트: https://github.com/rohanbalkondekar/instagram-dm-extractor
- 라이선스: MIT License.
- 개인정보 처리방침: `Yes`를 선택하고 [원본 정책](https://github.com/rohanbalkondekar/instagram-dm-extractor/blob/main/docs/PRIVACY.md)을 사용한다.

정책에는 계정 식별자와 사용자 이름, 개인 대화와 메타데이터, 웹 콘텐츠와 링크, 미디어 URL, `csrftoken`과 `ds_user_id` 쿠키, 로컬 PDF 대기 데이터, Instagram 또는 Meta 호스트와 Giphy에 대한 미디어 요청, Limited Use 조건이 설명되어 있다.

## 심사자에게 전달할 시험 방법

1. instagram.com에 로그인하고 DM 대화를 연다.
2. 확장 프로그램을 선택하고 날짜 범위를 고른 뒤 `Extract Messages`를 누른다.
3. 결과를 PDF, 텍스트, HTML, CSV, JSON 또는 Markdown으로 저장한다.
4. PDF 인쇄 페이지가 데이터를 읽은 뒤 로컬 저장소에서 `igdmPendingPdf`를 삭제하는지 확인한다.

권한은 `scripting`, PDF 대기 데이터를 위한 `storage`, 대화 조회와 API 호출을 위한 `https://www.instagram.com/*` 접근이다. 개발자는 계정이나 대화 데이터를 받지 않는다. 내보낸 HTML이나 PDF를 열면 Meta 호스트 또는 Giphy에 미디어 요청이 발생할 수 있다. 소스와 정책은 위 GitHub 저장소에서 확인할 수 있다.
