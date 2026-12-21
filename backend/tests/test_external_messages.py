from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from mindy.config import load_config
from mindy.core.clock import VirtualClock
from mindy.services import build_services
from mindy.stores.messages import render
from mindy.agents.voice import resolve_refs


def _save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')


def _service(tmp_path):
    cfg = load_config(data_dir=tmp_path / 'runtime')
    cfg.stories.vision = False
    cfg.adapters.message_sources = ['queue', 'stories', 'kakao', 'instagram']
    (tmp_path / 'kakao').mkdir()
    (tmp_path / 'instagram').mkdir()
    cfg.external_inputs.kakao.directory = str(tmp_path / 'kakao')
    cfg.external_inputs.kakao.rooms = {'friend': '지은'}
    cfg.external_inputs.instagram.directory = str(tmp_path / 'instagram')
    cfg.external_inputs.instagram.dm_threads = {'123': '지은'}
    cfg.external_inputs.instagram.story_users = {'friend': '지은'}
    service = build_services(cfg, VirtualClock(datetime(2026, 12, 22, 12, tzinfo=ZoneInfo('Asia/Seoul'))))
    service.people.upsert(person_id='p_friend', display_name='지은')
    return service


def test_real_connector_files_flow_into_collector_and_dedupe(tmp_path):
    s = _service(tmp_path)
    try:
        kakao = tmp_path / 'kakao' / 'friend.jsonl'
        kakao.parent.mkdir(parents=True, exist_ok=True)
        rows = [
            {'date': '2026년 12월 21일', 'time': '오후 2:01', 'sender': '지은', 'text': '공연 가고 싶어'},
            {'date': '2026년 12월 21일', 'time': '오후 2:02', 'sender': '(나)', 'text': '같이 가자'},
            {'date': '', 'time': '', 'sender': '지은', 'text': '시간을 알 수 없는 메시지'},
        ]
        kakao.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows), encoding='utf-8')
        dm = tmp_path / 'instagram/dm/123.json'
        _save(dm, {'thread': {'id': '123'}, 'messages': [
            {'sender': 'other', 'kind': 'text', 'text': '러닝 좋아해', 'capturedAt': '2026-12-22T00:00:00Z', 'timeLabel': '어제'}]})
        story = tmp_path / 'instagram/stories/friend/1760000000_55.json'
        _save(story, {'id': '55', 'takenAt': 1760000000, 'caption': '10km 완주', 'altText': '운동화', 'mediaFile': '../private.jpg'})
        assert s.collector.poll() == 5
        saved = s.messages.read('p_friend', limit=20)
        assert {m['source'] for m in saved} == {'kakao', 'instagram'}
        assert {m['text']: m['sender'] for m in saved if m['source'] == 'kakao'} == {'공연 가고 싶어': 'other', '같이 가자': 'self', '시간을 알 수 없는 메시지': 'other'}
        assert next(m for m in saved if m['text'] == '시간을 알 수 없는 메시지')['backfill'] == 1
        instagram_dm = next(m for m in saved if m['text'] == '러닝 좋아해')
        assert instagram_dm['backfill'] == 1
        assert json.loads(instagram_dm['meta'])['time_precision'] == 'observed'
        assert '발화 시각 미확인' in render([instagram_dm])
        cited, missing = resolve_refs(s, [instagram_dm['msg_id']])
        assert not missing and '발화 시각 미확인' in cited[0]['when']
        assert s.messages.last('p_friend')['text'] == '같이 가자'
        assert all(m['text'] != '러닝 좋아해' for m in s.messages.read('p_friend', since='2026-12-20T00:00:00+09:00'))
        instagram_story = next(m for m in saved if m['kind'] == 'story')
        assert json.loads(instagram_story['meta'])['image'] == ''
        assert s.collector.poll() == 0
        data = json.loads(dm.read_text())
        data['messages'].append({'sender': 'me', 'kind': 'text', 'text': '응원할게', 'capturedAt': '2026-12-22T00:01:00Z'})
        _save(dm, data)
        assert s.collector.poll() == 1
        assert s.collector.poll() == 0
    finally:
        s.db.close()


def test_unknown_unconfigured_and_malformed_sources_are_not_imported(tmp_path):
    s = _service(tmp_path)
    try:
        _save(tmp_path / 'instagram/dm/123.json', {'thread': {'id': '999'}, 'messages': [{'text': 'wrong account'}]})
        _save(tmp_path / 'instagram/dm/456.json', {'thread': {'id': '456'}, 'messages': []})
        p = tmp_path / 'kakao/friend.jsonl'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{bad json\n' + json.dumps({'date':'2026년 12월 21일','time':'오전 1:02','sender':'(알 수 없음)','text':'unknown'}), encoding='utf-8')
        assert s.collector.poll() == 0
    finally:
        s.db.close()


def test_local_connector_config_requires_explicit_opt_in(tmp_path, monkeypatch):
    import shutil
    base = Path(__file__).resolve().parents[1]
    shutil.copytree(base / 'config', tmp_path / 'config')
    local = tmp_path / 'config/adapters.local.toml'
    local.write_text('''[adapters]\nmessage_sources = ["queue", "stories", "kakao"]\n[external_inputs.kakao]\ndirectory = "/tmp/example"\n[external_inputs.kakao.rooms]\nfriend = "지은"\n''', encoding='utf-8')
    monkeypatch.delenv('MINDY_USE_LOCAL_ADAPTERS', raising=False)
    assert load_config(root=tmp_path).adapters.message_sources == ['queue', 'stories']
    monkeypatch.setenv('MINDY_USE_LOCAL_ADAPTERS', '1')
    cfg = load_config(root=tmp_path)
    assert cfg.adapters.message_sources == ['queue', 'stories', 'kakao']
    assert cfg.external_inputs.kakao.rooms == {'friend': '지은'}


def test_external_messages_reach_existing_event_bus(tmp_path):
    s = _service(tmp_path)
    try:
        path = tmp_path / 'kakao/friend.jsonl'
        path.write_text(json.dumps({'date':'2026년 12월 22일', 'time':'오전 10:00', 'sender':'지은', 'text':'전시 가보고 싶어'}, ensure_ascii=False), encoding='utf-8')
        assert s.collector.poll() == 1
        events = s.collector.close_batches(force=True)
        assert len(events) == 1
        assert events[0].type == 'MessagesReceived'
        assert events[0].subject == 'p_friend'
        assert events[0].payload['count'] == 1
        assert s.collector.poll() == 0
        assert s.collector.close_batches(force=True) == []
    finally:
        s.db.close()


def test_kakao_refresh_is_explicit_and_uses_only_guarded_read_command(tmp_path):
    import time
    s = _service(tmp_path)
    try:
        from mindy.adapters.external_messages import KakaoFileSource
        calls = tmp_path / 'calls.jsonl'
        script = tmp_path / 'connector'
        script.write_text('#!/usr/bin/env python3\nimport json, sys\nfrom pathlib import Path\np=Path('+repr(str(calls))+')\nwith p.open("a") as f: f.write(json.dumps(sys.argv[1:])+"\\n")\n', encoding='utf-8')
        script.chmod(0o700)
        cfg = s.cfg.external_inputs.kakao
        cfg.refresh_command = str(script)
        source = KakaoFileSource(cfg, s.db, s.cfg.runtime.timezone)
        assert source.poll() == []
        deadline = time.monotonic() + 3
        while source.refresh_status.get('friend') == 'running' and time.monotonic() < deadline:
            time.sleep(0.02)
            source.poll()
        assert source.poll() == []
        assert [json.loads(line) for line in calls.read_text().splitlines()] == [['read', 'friend', '--live']]
        assert source.refresh_status == {'friend': 'ok'}
        source.close()
    finally:
        s.db.close()


def test_slow_kakao_refresh_does_not_block_collector_and_stops_on_close(tmp_path):
    import time
    from mindy.adapters.external_messages import KakaoFileSource
    s = _service(tmp_path)
    source = None
    try:
        script = tmp_path / 'slow-connector'
        script.write_text('#!/usr/bin/env python3\nimport time\ntime.sleep(10)\n', encoding='utf-8')
        script.chmod(0o700)
        s.cfg.external_inputs.kakao.refresh_command = str(script)
        source = KakaoFileSource(s.cfg.external_inputs.kakao, s.db, s.cfg.runtime.timezone)
        start = time.monotonic()
        source.poll()
        assert time.monotonic() - start < 1
        process = source._running[1]
        source.close()
        assert process.poll() is not None
    finally:
        if source:
            source.close()
        s.db.close()
