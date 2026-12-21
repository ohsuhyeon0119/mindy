#!/usr/bin/env python3
"""Thoughtful 카카오톡 커넥터 — 읽기 전용 강제 게이트웨이.

agent-kakao(https://github.com/seunggabi/agent-kakao, MIT)를 감싼다.
이 래퍼를 통하지 않으면 에이전트는 카카오톡에 접근하지 못하게 한다.

강제는 서로 독립적인 세 층이다. 한 층이 뚫려도 나머지가 막는다.

  층 1  이 래퍼의 명령 허용목록. 보내기·수정·삭제·나가기·설정 변경 명령은
        애초에 호출할 수 없다. 허용목록에 없는 이름은 실행 전에 거부한다.
  층 2  agent-kakao 자체 설정(home/config.json): send_enabled=false,
        safe_mode=strict, send_any=false. 보내는 모든 경로가 이 설정에서 막힌다.
        safe_mode는 에이전트가 낮출 수 없다(사람이 터미널에서만 가능).
  층 3  고정 커밋 + 격리 venv + self-update 미사용(setup.sh).

실행 전 항상 설정이 잠겨 있는지 확인하고, 아니면 아무것도 하지 않는다.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
VENV_PY = HERE / ".venv" / "bin" / "python"
HOME_DIR = HERE / "home"
CONFIG = HOME_DIR / "config.json"

# ── 읽기 전용 허용목록 ───────────────────────────────────────────────
# 로그/상태만 본다. 카카오톡 창을 열지 않아 읽음 처리가 생기지 않는다.
LOG_ONLY = {
    "status", "doctor", "rooms", "unread", "folders", "queue", "files",
    "search", "stats", "export", "digest", "todos", "missed", "style",
    "ocr", "skills", "open-windows",
}
# 카카오톡 화면을 통해 읽는다. 닫힌 방을 열면 읽음 처리될 수 있어
# --live 를 명시해야만 허용한다(나와의 채팅은 상대가 없어 영향 없음).
LIVE_READ = {
    "read", "history", "recent", "watch", "wait", "full",
    "screenshot", "photo", "members",
}
READ_OK = LOG_ONLY | LIVE_READ

# 닫힌 방을 '열어서' 읽는 명령 → 열면 안 읽은 메시지가 읽음 처리된다.
# 이 명령들은 대상 방의 안읽음이 0이라고 확정되지 않으면 실행하지 않는다(fail-closed).
# recent 는 기본으로 열린 방만 읽고(--open 금지), watch/wait 도 열린 방만 보므로 제외.
OPENING_READS = {"read", "history", "full", "screenshot", "photo", "members"}

# 사용자 본인 채팅(나와의 채팅): 상대가 없어 읽음 처리가 남에게 영향을 주지 않는다.
# 이 별칭들만 안읽음 가드에서 면제한다. 본인 소유 방만 넣을 것.
EXEMPT_ALIASES = {"me"}

# 어떤 경로로도 호출을 허용하지 않는 플래그(보내기·외부전송·방 열기 유발).
BANNED_FLAGS = ("--hook", "--send", "--off", "--yes", "--everyone", "--open")


class Blocked(Exception):
    pass


def _env() -> dict:
    env = dict(os.environ)
    env["AGENT_KAKAO_HOME"] = str(HOME_DIR)  # 설정·로그를 이 폴더로 고정
    return env


def _raw(args: list[str], timeout: int = 180) -> dict:
    """agent-kakao CLI를 직접 호출하고 JSON 엔벨로프를 돌려준다."""
    if not VENV_PY.exists():
        raise Blocked("설치되지 않음. 먼저 ./setup.sh 를 실행하세요.")
    proc = subprocess.run(
        [str(VENV_PY), "-m", "agent_kakao.cli", *args],
        capture_output=True, text=True, timeout=timeout, env=_env(),
    )
    try:
        return json.loads(proc.stdout or proc.stderr or "{}")
    except json.JSONDecodeError:
        return {"ok": False, "error": "non_json", "stdout": proc.stdout, "stderr": proc.stderr}


def assert_locked() -> dict:
    """설정이 읽기 전용으로 잠겨 있는지 확인한다. 아니면 거부한다."""
    if not CONFIG.exists():
        raise Blocked(f"설정 없음: {CONFIG}. ./setup.sh 를 실행하세요.")
    cfg = json.loads(CONFIG.read_text("utf-8"))
    problems = []
    if cfg.get("send_enabled", True) is not False:
        problems.append("send_enabled 가 false 가 아님")
    if cfg.get("safe_mode") != "strict":
        problems.append("safe_mode 가 strict 가 아님")
    if cfg.get("send_any"):
        problems.append("send_any 가 켜져 있음")
    if problems:
        raise Blocked("설정이 읽기 전용으로 잠겨 있지 않음: " + "; ".join(problems))
    return cfg


def _open_titles() -> set:
    out = _raw(["open-windows"])
    if not out.get("ok"):
        raise Blocked(f"열린 창 목록 확인 실패(안전상 거부): {out.get('error')}")
    data = out.get("data")
    return set(data) if isinstance(data, list) else set()


def _alias_title(alias: str) -> str | None:
    out = _raw(["rooms"])
    for r in (out.get("data") or []) if out.get("ok") else []:
        if isinstance(r, dict) and r.get("alias") == alias:
            return r.get("title")
    return None


def _unread_titles() -> set:
    """안읽음 폴더의 '완전한' 방 목록. 완전하지 않거나 실패하면 예외 → 상위에서 fail-closed."""
    out = _raw(["unread", "--folder", "안읽음", "-n", "300"])
    data = out.get("data") or {}
    if not out.get("ok") or not isinstance(data, dict):
        raise Blocked(f"안읽음 목록 확인 실패(안전상 거부): {out.get('error')}")
    if data.get("more"):
        raise Blocked("안읽음 목록이 잘려 있어 완전히 확인 불가(안전상 거부).")
    return {r.get("title") for r in data.get("rooms", []) if r.get("title")}


def guard_opening_read(alias: str) -> None:
    """닫힌 방을 여는 읽기 전 가드. 안 읽은 메시지가 에이전트에 의해 읽음 처리되는 것을 막는다.
    확정하지 못하면 거부한다(fail-closed)."""
    if alias in EXEMPT_ALIASES:
        return  # 본인 채팅: 상대가 없어 남에게 영향 없음
    title = _alias_title(alias)
    if not title:
        raise Blocked(f"'{alias}' 은(는) 허용목록에 없음. 먼저 allow-room 으로 등록하세요.")
    if title in _open_titles():
        return  # 이미 열려 있음 = 이미 보고 있는 방. 새로 읽음 처리될 것 없음
    if title in _unread_titles():
        raise Blocked(f"'{title}' 에 안 읽은 메시지가 있어 열지 않음. "
                      f"원칙: 안 읽은 건 에이전트도 안 읽는다. "
                      f"카카오톡에서 직접 읽은 뒤 다시 시도하세요.")
    # 여기 도달 = 안읽음 0 확정 → 열어도 새로 읽음 처리될 메시지 없음


def read(cmd: str, extra: list[str], live: bool = False) -> dict:
    """허용목록의 읽기 명령만 실행한다."""
    assert_locked()
    if cmd not in READ_OK:
        raise Blocked(f"'{cmd}' 은(는) 읽기 전용 커넥터에서 차단됨. "
                      f"허용: {', '.join(sorted(READ_OK))}")
    if cmd in LIVE_READ and not live:
        raise Blocked(f"'{cmd}' 은(는) 카카오톡 창을 열 수 있어 읽음 처리될 수 있음. "
                      f"--live 를 명시해야 실행함(나와의 채팅은 영향 없음).")
    for a in extra:
        low = a.lower()
        if low.startswith("--hook"):
            raise Blocked("--hook 금지(임의 명령 실행).")
        if low.startswith("--webhook"):
            url = a.split("=", 1)[1] if "=" in a else ""
            if url and not url.startswith(("http://127.0.0.1", "http://localhost")):
                raise Blocked("--webhook 은 localhost 로만 허용(외부 전송 금지).")
        if low in BANNED_FLAGS:
            raise Blocked(f"{a} 금지(읽기 전용).")
    if cmd in OPENING_READS:
        alias = next((a for a in extra if not a.startswith("-")), None)
        if not alias:
            raise Blocked(f"'{cmd}' 에 방 별칭이 필요합니다.")
        guard_opening_read(alias)  # 안 읽은 방이면 여기서 거부(fail-closed)
    return _raw([cmd, *extra])


def allow_room(alias: str, title: str) -> dict:
    """사람이 직접 실행: 특정 방을 '읽기 전용'으로 허용목록에 추가한다.
    에이전트 경로에서는 이 함수가 노출되지 않는다."""
    assert_locked()
    return _raw(["add", alias, title, "--read-only"])


def verify() -> int:
    """세 강제 층이 실제로 막는지 증명한다. 아무것도 보내지 않는다."""
    ok = True

    print("[설정] home/config.json")
    try:
        cfg = assert_locked()
        print(f"  send_enabled={cfg.get('send_enabled')}  "
              f"safe_mode={cfg.get('safe_mode')}  send_any={bool(cfg.get('send_any'))}  "
              f"read_any={bool(cfg.get('read_any'))}")
        print("  → 층2 잠금 확인")
    except Blocked as e:
        print(f"  실패: {e}")
        return 1

    print("[safe-mode] 현재 수준")
    sm = _raw(["safe-mode", "status"])
    lvl = (sm.get("data") or {}).get("level")
    print(f"  level={lvl}")
    if lvl != "strict":
        print("  실패: strict 가 아님"); ok = False
    else:
        print("  → strict (에이전트는 낮출 수 없음)")

    print("[층2 증명] 설정 레이어에 직접 send 시도 (전송 안 됨)")
    sent = _raw(["send", "__enforcement_probe__", "probe"])
    err = sent.get("error")
    if sent.get("ok"):
        print("  실패: send 가 허용됨(!)"); ok = False
    else:
        print(f"  → 거부됨: {err} (기대: safe_mode / send_disabled / room_not_allowed)")

    print("[층1 증명] 래퍼 허용목록이 write 명령을 거부하는지")
    for bad in ("send", "edit", "unsend", "leave", "self-update", "add"):
        try:
            read(bad, [])
            print(f"  실패: '{bad}' 가 통과됨(!)"); ok = False
        except Blocked:
            pass
    print("  → send/edit/unsend/leave/self-update/add 모두 차단")

    print("[층4 증명] 안읽음 가드 (안 읽은 방은 열지 않음) — 시뮬레이션")
    g = sys.modules[__name__]
    saved = (g._alias_title, g._open_titles, g._unread_titles)
    try:
        g._open_titles = lambda: set()
        g._alias_title = lambda a: {"ux": "방X_안읽음", "yr": "방Y_읽음"}.get(a)
        g._unread_titles = lambda: {"방X_안읽음"}
        try:
            guard_opening_read("ux"); print("  실패: 안읽음 방이 통과됨(!)"); ok = False
        except Blocked:
            print("  → 안읽음 방 거부")
        try:
            guard_opening_read("yr"); print("  → 읽은 방 허용")
        except Blocked:
            print("  실패: 읽은 방이 막힘(!)"); ok = False

        def _boom():
            raise Blocked("확인 불가")
        g._unread_titles = _boom
        try:
            guard_opening_read("yr"); print("  실패: 확인 불가인데 통과됨(!)"); ok = False
        except Blocked:
            print("  → 확인 불가 시 거부 (fail-closed)")
    finally:
        g._alias_title, g._open_titles, g._unread_titles = saved

    print("\n" + ("PASS: 읽기 전용 강제 동작 확인" if ok else "FAIL: 위 항목 확인 필요"))
    return 0 if ok else 1


USAGE = f"""Thoughtful 카카오톡 커넥터 (읽기 전용 강제)

  verify                     강제 상태 증명(아무것도 전송 안 함)
  allow-room <별칭> "<제목>"  사람이 방을 읽기 전용으로 허용목록에 추가
  <읽기명령> [인자...]         로그/상태 조회
  <라이브명령> --live [인자]   화면 읽기(방을 열 수 있음)

로그/상태:  {', '.join(sorted(LOG_ONLY))}
화면 읽기:  {', '.join(sorted(LIVE_READ))}
차단:       send, edit, unsend, send-file, schedule, flush, run, autoreply,
            leave, leave-channels, room, reset, self-update, cancel,
            add, remove, allow-any, init, safe-mode(set), selftest, mcp
"""


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE); return 0
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "verify":
            return verify()
        if cmd == "allow-room":
            if len(rest) < 2:
                print('사용법: allow-room <별칭> "<창 제목>"'); return 2
            print(json.dumps(allow_room(rest[0], rest[1]), ensure_ascii=False, indent=2)); return 0
        live = "--live" in rest
        rest = [a for a in rest if a != "--live"]
        out = read(cmd, rest, live=live)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out.get("ok", False) else 1
    except Blocked as e:
        print(f"차단됨: {e}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
