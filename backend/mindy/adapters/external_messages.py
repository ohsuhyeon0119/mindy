"""Opt-in import of local connector output. These sources never open external apps."""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from mindy.ports import RawMessage


def _timestamp(value: str, timezone: str) -> datetime | None:
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result if result.tzinfo else result.replace(tzinfo=ZoneInfo(timezone))
    except (ValueError, AttributeError, TypeError):
        return None


def _kakao_time(date: str, time: str, timezone: str) -> datetime | None:
    if not isinstance(date, str) or not isinstance(time, str):
        return None
    date, time = date.strip(), time.strip()
    d = re.fullmatch(r'(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일(?:\s*\S+요일)?', date)
    t = re.fullmatch(r'(?:(오전|오후|AM|PM)\s*)?(\d{1,2}):(\d{2})(?::(\d{2}))?', time, re.IGNORECASE)
    if not d or not t:
        return None
    year, month, day = map(int, d.groups())
    period, hh, mm, ss = t.groups()
    hour = int(hh)
    if period:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if period.upper() in ('오후', 'PM') else 0)
    try:
        return datetime(year, month, day, hour, int(mm), int(ss or 0), tzinfo=ZoneInfo(timezone))
    except ValueError:
        return None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return None


def _new(db, message_id: str) -> bool:
    return db.one('SELECT 1 FROM messages WHERE msg_id=?', (message_id,)) is None


def _safe_file(directory: Path, filename: str) -> Path | None:
    if not filename or Path(filename).name != filename:
        return None
    root = directory.resolve()
    path = (root / filename).resolve()
    return path if path.parent == root else None


class KakaoFileSource:
    name = 'kakao'

    def __init__(self, cfg, db, timezone: str):
        if not cfg.directory or not cfg.rooms:
            raise ValueError('kakao requires an explicit directory and room mapping')
        self.directory, self.rooms, self.self_senders = Path(cfg.directory).expanduser(), cfg.rooms, set(cfg.self_senders)
        if not self.directory.is_absolute() or not self.directory.is_dir():
            raise ValueError('kakao connector directory must be an existing absolute path')
        self.command = Path(cfg.refresh_command).expanduser() if cfg.refresh_command else None
        if self.command and (not self.command.is_absolute() or not self.command.is_file()):
            raise ValueError('kakao refresh command must be an existing absolute path')
        if cfg.refresh_interval_seconds < 30 or not 1 <= cfg.refresh_timeout_seconds <= 180:
            raise ValueError('invalid kakao refresh interval or timeout')
        self.refresh_interval, self.refresh_timeout = cfg.refresh_interval_seconds, cfg.refresh_timeout_seconds
        self._last_refresh: dict[str, float] = {}
        self.refresh_status: dict[str, str] = {}
        self._running: tuple[str, subprocess.Popen, float] | None = None
        self.db, self.timezone = db, timezone

    @staticmethod
    def _stop(process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=2)
        except ProcessLookupError:
            process.wait()
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()

    def _refresh(self) -> None:
        if not self.command:
            return
        now = time.monotonic()
        if self._running:
            alias, process, started = self._running
            result = process.poll()
            if result is None and now - started < self.refresh_timeout:
                return
            if result is None:
                self._stop(process)
                self.refresh_status[alias] = 'timeout'
            else:
                self.refresh_status[alias] = 'ok' if result == 0 else 'failed'
            self._running = None
        # The Kakao UI is shared: start at most one guarded read at a time.
        for alias, person in self.rooms.items():
            if not person or not re.fullmatch(r'[A-Za-z0-9_-]+', alias):
                continue
            if now - self._last_refresh.get(alias, float('-inf')) < self.refresh_interval:
                continue
            self._last_refresh[alias] = now
            try:
                process = subprocess.Popen([str(self.command), 'read', alias, '--live'],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self._running = (alias, process, now)
                self.refresh_status[alias] = 'running'
            except OSError:
                self.refresh_status[alias] = 'unavailable'
            break

    def close(self) -> None:
        if self._running:
            _, process, _ = self._running
            self._stop(process)
            self._running = None

    def poll(self) -> list[RawMessage]:
        out = []
        self._refresh()
        for alias, person in self.rooms.items():
            if not re.fullmatch(r'[A-Za-z0-9_-]+', alias) or not person:
                continue
            path = _safe_file(self.directory, alias + '.jsonl')
            if path is None:
                continue
            try:
                lines = path.read_text(encoding='utf-8').splitlines()
            except (OSError, UnicodeError):
                continue
            counts = defaultdict(int)
            for line in lines:
                try:
                    m = json.loads(line)
                except (ValueError, TypeError):
                    continue
                if not isinstance(m, dict):
                    continue
                text, sender = m.get('text'), m.get('sender')
                ts = _kakao_time(m.get('date', ''), m.get('time', ''), self.timezone)
                if not isinstance(text, str) or not text.strip() or not isinstance(sender, str) or not sender or '알 수 없음' in sender:
                    continue
                uncertain = ts is None
                if uncertain:
                    try:
                        ts = datetime.fromtimestamp(path.stat().st_mtime, ZoneInfo(self.timezone))
                    except OSError:
                        continue
                identity = json.dumps([alias, m.get('date'), m.get('time'), sender, text], ensure_ascii=False, separators=(',', ':'))
                digest = hashlib.sha256(identity.encode()).hexdigest()[:24]
                counts[digest] += 1
                mid = f'msg_kakao_{alias}_{digest}_{counts[digest]}'
                if _new(self.db, mid):
                    out.append(RawMessage('kakao', person, 'self' if sender in self.self_senders or m.get('sender_source') == 'self_position' else 'other', ts, text, mid,
                                          meta={'time_uncertain': uncertain, 'time_precision': 'observed' if uncertain else 'minute'}))
        return out


class InstagramFileSource:
    name = 'instagram'

    def __init__(self, cfg, db, timezone: str):
        if not cfg.directory or not (cfg.dm_threads or cfg.story_users):
            raise ValueError('instagram requires an explicit directory and thread or story mapping')
        self.directory, self.threads, self.users = Path(cfg.directory).expanduser(), cfg.dm_threads, cfg.story_users
        if not self.directory.is_absolute() or not self.directory.is_dir():
            raise ValueError('instagram connector directory must be an existing absolute path')
        self.db, self.timezone = db, timezone

    def poll(self) -> list[RawMessage]:
        out = []
        for thread_id, person in self.threads.items():
            if not re.fullmatch(r'[0-9]+', thread_id) or not person:
                continue
            path = _safe_file(self.directory / 'dm', thread_id + '.json')
            data = _read_json(path) if path else None
            if not isinstance(data, dict) or not isinstance(data.get('thread'), dict) or str(data['thread'].get('id', '')) != thread_id:
                continue
            messages = data.get('messages')
            if not isinstance(messages, list):
                continue
            for index, m in enumerate(messages):
                if not isinstance(m, dict) or m.get('kind') == 'gap':
                    continue
                text, sender = m.get('text'), m.get('sender')
                ts = _timestamp(m.get('capturedAt', ''), self.timezone)
                if not isinstance(text, str) or not text.strip() or not isinstance(sender, str) or not sender or not ts:
                    continue
                mid = f'msg_instagram_{thread_id}_{index}'
                if _new(self.db, mid):
                    out.append(RawMessage('instagram', person, 'self' if sender == 'me' else 'other', ts, text, mid,
                                          meta={'time_uncertain': True, 'time_precision': 'observed', 'source_time_label': str(m.get('timeLabel') or '')}))
        for username, person in self.users.items():
            if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._]{0,59}', username) or not person:
                continue
            folder = (self.directory / 'stories' / username).resolve()
            if folder.parent != (self.directory / 'stories').resolve() or not folder.is_dir():
                continue
            for path in sorted(folder.glob('*.json')):
                data = _read_json(path)
                if not isinstance(data, dict):
                    continue
                story_id, taken = str(data.get('id') or ''), data.get('takenAt')
                if not re.fullmatch(r'[0-9_]+', story_id) or not isinstance(taken, (int, float)) or taken <= 0:
                    continue
                try:
                    ts = datetime.fromtimestamp(taken, ZoneInfo(self.timezone))
                except (OverflowError, OSError, ValueError):
                    continue
                mid = f'story_instagram_{story_id}'
                if not _new(self.db, mid):
                    continue
                media = _safe_file(folder, str(data.get('mediaFile') or ''))
                image = str(media) if media and media.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp') and media.is_file() else ''
                out.append(RawMessage('instagram', person, 'other', ts, str(data.get('caption') or ''), mid, kind='story',
                                      meta={'image': image, 'alt': str(data.get('altText') or ''), 'story_id': story_id, 'time_precision': 'exact'}))
        return out
