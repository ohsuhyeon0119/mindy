#!/usr/bin/env bash
# agent-kakao를 고정 커밋으로 받아 격리된 venv에 설치하고, 읽기 전용 설정을 깐다.
# self-update는 쓰지 않는다. 설정·로그는 이 폴더의 home/ 안에만 둔다(사생활 데이터, gitignore).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PIN="103b5377ea36981a09796feeee6fb764edf6ab8e"   # 코드 검토를 마친 커밋 (2026-12-10)
REPO="https://github.com/seunggabi/agent-kakao.git"

VENDOR="$HERE/vendor/agent-kakao"
VENV="$HERE/.venv"
HOME_DIR="$HERE/home"

echo "[1/4] 고정 커밋으로 소스 받기: $PIN"
if [ ! -d "$VENDOR/.git" ]; then
  git clone "$REPO" "$VENDOR"
fi
git -C "$VENDOR" fetch --depth 1 origin "$PIN"
git -C "$VENDOR" checkout -q "$PIN"
echo "    현재 커밋: $(git -C "$VENDOR" rev-parse HEAD)"

echo "[2/4] 격리된 venv 만들기 (Python 3.13)"
if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.13 "$VENV"
  VIRTUAL_ENV="$VENV" uv pip install -q "$VENDOR"
else
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q "$VENDOR"
fi

echo "[3/4] 읽기 전용 설정 설치 (home/config.json)"
mkdir -p "$HOME_DIR"
chmod 700 "$HOME_DIR"
if [ -f "$HOME_DIR/config.json" ]; then
  echo "    이미 있음. 덮어쓰지 않음: $HOME_DIR/config.json"
else
  cp "$HERE/config.locked.json" "$HOME_DIR/config.json"
fi

echo "[4/4] 강제 상태 확인"
AGENT_KAKAO_HOME="$HOME_DIR" "$VENV/bin/python" "$HERE/kakao_connector.py" verify

echo
echo "완료. 사용법은 README.md 참고."
echo "예) 읽기 전용 상태 확인:  ./kakao  verify"
echo "    허용 대화방 등록:      ./kakao  allow-room <별칭> \"<창 제목>\""
