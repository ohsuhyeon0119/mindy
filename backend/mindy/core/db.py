"""SQLite 하나. 도구가 여러 스레드에서 부르므로 연결 하나를 잠금으로 보호한다."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE NOT NULL,
  kind TEXT NOT NULL,              -- event | command
  type TEXT NOT NULL,
  source TEXT NOT NULL,
  subject TEXT,                    -- 순서를 지키는 대상: 사람, watch, 세션
  payload TEXT NOT NULL,
  occurred_at TEXT NOT NULL,
  correlation_id TEXT NOT NULL,
  causation_id TEXT,
  dedupe_key TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS deliveries (
  event_id TEXT NOT NULL,
  consumer TEXT NOT NULL,
  order_key TEXT NOT NULL,
  status TEXT NOT NULL,            -- PENDING | RUNNING | DONE | FAILED
  attempts INTEGER NOT NULL DEFAULT 0,
  available_at TEXT NOT NULL,
  lease_until TEXT,
  error TEXT,
  PRIMARY KEY (event_id, consumer)
);
CREATE TABLE IF NOT EXISTS people (
  person_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, aliases TEXT NOT NULL DEFAULT '[]',
  relation TEXT, cadence_days INTEGER, birthday TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  msg_id TEXT UNIQUE NOT NULL, source TEXT NOT NULL, person_id TEXT NOT NULL,
  sender TEXT NOT NULL,            -- self | other
  ts TEXT NOT NULL, text TEXT NOT NULL, batch_id TEXT, backfill INTEGER NOT NULL DEFAULT 0,
  kind TEXT NOT NULL DEFAULT 'message',   -- message | call | story
  meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS proposals (
  proposal_id TEXT PRIMARY KEY, person_id TEXT NOT NULL, topic TEXT NOT NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL,
  snoozed_until TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proposal_versions (
  proposal_id TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL, change_summary TEXT,
  created_at TEXT NOT NULL, event_id TEXT, PRIMARY KEY (proposal_id, version)
);
CREATE TABLE IF NOT EXISTS proposal_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT NOT NULL, at TEXT NOT NULL,
  actor TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT
);
CREATE TABLE IF NOT EXISTS watches (
  watch_id TEXT PRIMARY KEY, person_id TEXT, topic TEXT NOT NULL, objective TEXT NOT NULL,
  sources TEXT NOT NULL DEFAULT '[]', queries TEXT NOT NULL DEFAULT '[]',
  interval_hours REAL NOT NULL, next_run_at TEXT NOT NULL, last_run_at TEXT,
  empty_runs INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', known TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL, proposal_id TEXT, created_at TEXT NOT NULL, closed_reason TEXT
);
CREATE TABLE IF NOT EXISTS checks (
  check_id TEXT PRIMARY KEY, person_id TEXT, topic TEXT, objective TEXT NOT NULL, due_at TEXT NOT NULL,
  proposal_id TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT NOT NULL, stage TEXT NOT NULL, urgency TEXT NOT NULL,
  title TEXT NOT NULL, body TEXT NOT NULL, reason TEXT, status TEXT NOT NULL,  -- HELD | SENT | SUPPRESSED
  status_reason TEXT, created_at TEXT NOT NULL, send_after TEXT, sent_at TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
  approval_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, proposal_id TEXT, actions TEXT NOT NULL,
  interrupt_ids TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, decided_at TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS executions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, proposal_id TEXT, step TEXT NOT NULL,
  status TEXT NOT NULL, detail TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS session_flags (session_id TEXT PRIMARY KEY, stop_requested INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, at TEXT NOT NULL,
  sources TEXT NOT NULL DEFAULT '[]'      -- 이 답에 붙인 근거(출처로 풀어 둔 것)
);
CREATE TABLE IF NOT EXISTS agent_runs (
  run_id TEXT PRIMARY KEY, agent TEXT NOT NULL, event_id TEXT NOT NULL, event_type TEXT NOT NULL,
  thread_id TEXT NOT NULL, status TEXT NOT NULL, result TEXT, input_tokens INTEGER DEFAULT 0,
  output_tokens INTEGER DEFAULT 0, model_calls INTEGER DEFAULT 0, started_at TEXT NOT NULL, ended_at TEXT, wall_seconds REAL
);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, agent TEXT, event_id TEXT, tool TEXT NOT NULL,
  args TEXT NOT NULL, status TEXT NOT NULL, result TEXT, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Database:
    def __init__(self, path: Path | str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.RLock()
        self._depth = 0
        with self._lock:
            self._conn.executescript(SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """중첩 가능한 트랜잭션. 가장 바깥이 끝날 때 커밋한다."""
        with self._lock:
            outer = self._depth == 0
            if outer:
                self._conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self._conn
            except BaseException:
                self._depth -= 1
                if outer:
                    self._conn.execute("ROLLBACK")
                raise
            else:
                self._depth -= 1
                if outer:
                    self._conn.execute("COMMIT")

    def all(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def run(self, sql: str, params: tuple | dict = ()) -> int:
        with self.tx() as c:
            return c.execute(sql, params).rowcount

    def kv_get(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def kv_set(self, key: str, value: Any) -> None:
        self.run("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, json.dumps(value, ensure_ascii=False)))

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)
