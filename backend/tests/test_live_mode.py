import asyncio
import json
import os
import shutil
import threading
import tomllib
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from mindy.agents.tools import get_calendar, open_booking
from mindy.live import live_config, make_handler, make_setup_text, open_live, setup_interactive


@pytest.fixture
def live_root(tmp_path, monkeypatch):
    original = Path(__file__).resolve().parents[1]
    for name in ('config', 'prompts', 'skills'):
        shutil.copytree(original / name, tmp_path / name)
    kakao = tmp_path / 'kakao'
    instagram = tmp_path / 'instagram'
    kakao.mkdir(); instagram.mkdir()
    people = [{'id': 'p_friend', 'name': '가상친구', 'relation': '친구',
               'kakao': 'friend', 'instagram_dm': '123', 'instagram_story': 'friend'}]
    text = make_setup_text(sources=['kakao', 'instagram'], kakao_dir=str(kakao),
                           instagram_dir=str(instagram), people=people)
    (tmp_path / 'config/adapters.local.toml').write_text(text, encoding='utf-8')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only')
    monkeypatch.delenv('LANGSMITH_API_KEY', raising=False)
    monkeypatch.delenv('LANG_API_KEY', raising=False)
    return tmp_path, kakao, instagram


def test_setup_file_has_people_and_mappings_and_never_overwrites(tmp_path, monkeypatch):
    path = tmp_path / 'config.toml'
    kakao = tmp_path / 'kakao'; kakao.mkdir()
    instagram = tmp_path / 'instagram'; instagram.mkdir()
    answers = iter(['kakao,instagram', str(kakao), '', str(instagram), 'p_friend',
                    '가상친구', '친구', 'room1', '123', 'friend', 'n', ''])
    monkeypatch.setattr('builtins.input', lambda _: next(answers))
    setup_interactive(path)
    data = tomllib.loads(path.read_text(encoding='utf-8'))
    assert data['people']['p_friend']['display_name'] == '가상친구'
    assert data['external_inputs']['kakao']['rooms']['room1'] == 'p_friend'
    assert data['external_inputs']['instagram']['dm_threads']['123'] == 'p_friend'
    assert data['external_inputs']['instagram']['story_users']['friend'] == 'p_friend'
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        setup_interactive(path)


def test_setup_rejects_invalid_or_duplicate_mappings():
    with pytest.raises(ValueError):
        make_setup_text(sources=['kakao'], kakao_dir='/tmp/k', people=[
            {'id': 'p_one', 'name': 'A', 'kakao': 'same'},
            {'id': 'p_two', 'name': 'B', 'kakao': 'same'}])
    with pytest.raises(ValueError):
        make_setup_text(sources=['instagram'], instagram_dir='/tmp/i',
                        people=[{'id': 'p_one', 'name': 'A', 'instagram_dm': '../x'}])


@pytest.mark.asyncio
async def test_real_sources_registration_events_and_ios_api(live_root):
    root, kakao, instagram = live_root
    cfg = live_config(root=root, data_dir=root / 'data/live')
    cfg.stories.vision = False
    assert cfg.adapters.message_sources == ['kakao', 'instagram']
    assert cfg.sources == {} and cfg.adapters.booking == 'unavailable' and cfg.adapters.calendar == 'unavailable'
    rows = [{'date': '2026년 12월 21일', 'time': '오후 2:01', 'sender': '가상친구', 'text': '가상의 취향'}]
    (kakao / 'friend.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows), encoding='utf-8')
    (instagram / 'dm').mkdir()
    (instagram / 'dm/123.json').write_text(json.dumps({'thread': {'id': '123'}, 'messages': [
        {'sender': 'friend', 'kind': 'text', 'text': '가상의 DM', 'capturedAt': '2026-12-22T00:00:00Z'}]}, ensure_ascii=False), encoding='utf-8')
    async with open_live(cfg, 0, start_worker=False) as view:
        S = view.r.S
        assert S.people.get('p_friend')['display_name'] == '가상친구'
        assert S.collector.poll() == 2
        assert len(S.collector.close_batches(force=True)) == 1
        assert len(S.messages.read('p_friend')) == 2
        assert S.collector.poll() == 0
        assert json.loads(get_calendar(S)('2026-12-01', '2026-12-31'))['available'] is False
        assert '지원하지 않습니다' in open_booking(S)('any')
        with pytest.raises(ValueError, match='실제 예약'):
            S.booking.hold('missing', 'seat', 1)
        assert not S.world.load()['bookings']
        prop = S.proposals.create(person_id='p_friend', topic='test', kind='contact', title='가상 제안',
                                  status='PROPOSED', body={'summary': '가상 예시'}, source='test')
        state = view.app_state()
        assert state['mode'] == 'real' and state['people'][0]['name'] == '가상친구'
        assert state['people'][0]['messenger'] == 'instagram'
        assert state['bookings'] == [] and state['calendar'] == [] and state['approvals'] == []
        with pytest.raises(ValueError, match='실제 예약'):
            await view.live_act('approval', {'session': 'x', 'answer': 'approve'})
        assert state['proposals'][0]['person_app_id'] == 'p_friend'
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(view, asyncio.get_running_loop()))
        view.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        def request():
            with urlopen(base + '/api/app') as response:
                snapshot = json.load(response)
            body = json.dumps({'kind': 'chat', 'arg': {'session': prop['proposal_id'], 'text': '가상 질문'}}).encode()
            with urlopen(Request(base + '/api/act', data=body, headers={'Content-Type': 'application/json'})) as response:
                accepted = json.load(response)
            return snapshot, accepted
        try:
            snapshot, accepted = await asyncio.to_thread(request)
            assert snapshot['mode'] == 'real' and accepted['ok']
            assert S.db.one("SELECT text FROM chat_messages WHERE role='user'")['text'] == '가상 질문'
            assert any(e.type == 'UserMessage' for e in S.bus.log())
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close(); thread.join()
    # The real store persists between restarts and is separate from replay data.
    async with open_live(cfg, 0, start_worker=False) as again:
        assert again.r.S.people.get('p_friend')['display_name'] == '가상친구'
        assert len(again.r.S.messages.read('p_friend')) == 2
        assert len([e for e in again.r.S.bus.log() if e.type == 'ProfileChanged']) == 1


@pytest.mark.asyncio
async def test_real_mode_rejects_unregistered_mapping(live_root):
    root, _, _ = live_root
    cfg = live_config(root=root, data_dir=root / 'data/live')
    cfg.external_inputs.kakao.rooms['friend'] = 'p_someone_else'
    with pytest.raises(ValueError, match='people'):
        async with open_live(cfg, 0, start_worker=False):
            pass


@pytest.mark.asyncio
async def test_real_input_reaches_agent_pipeline_and_ios_state_with_stubbed_models(live_root, monkeypatch):
    """Exercise the event flow with deterministic agent stubs, without paid calls."""
    from mindy.agents.schemas import MemoryResult
    import mindy.agents.factory as factory

    root, kakao, _ = live_root
    cfg = live_config(root=root, data_dir=root / 'data/live')
    cfg.stories.vision = False
    kakao.joinpath('friend.jsonl').write_text(json.dumps({
        'date': '2026년 12월 21일', 'time': '오후 2:01', 'sender': '가상친구', 'text': '가상 관심사'
    }, ensure_ascii=False), encoding='utf-8')

    class StubGraph:
        def __init__(self, name, S): self.name, self.S = name, S
        async def ainvoke(self, inp, context, config):
            if self.name == 'human_modeling':
                changed = context.event_type == 'MessagesReceived'
                if changed:
                    path = self.S.wiki.root / 'people' / 'p_friend.md'
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('# p_friend\n\n## 이 사람\n- 가상 관심사\n', encoding='utf-8')
                return {'messages': [], 'structured_response': MemoryResult(changed=changed, summary='가상 기억')}
            if self.name == 'proposal' and context.event_type == 'MemoryUpdated':
                self.S.proposals.create(person_id='p_friend', topic='test', kind='contact', title='가상 제안',
                                        status='PROPOSED', body={'summary': '가상 결과'}, source='test')
            return {'messages': []}

    monkeypatch.setattr(factory, 'build_agent', lambda name, S, saver: StubGraph(name, S))
    async with open_live(cfg, 0, start_worker=False) as view:
        assert view.r.S.collector.poll() == 1
        view.r.S.collector.close_batches(force=True)
        await view.r.m.runtime.drain()
        state = view.app_state()
        assert state['people'][0]['name'] == '가상친구'
        assert '가상 관심사' in state['people'][0]['memory']
        assert state['proposals'][0]['title'] == '가상 제안'
        assert {'MessagesReceived', 'MemoryUpdated', 'ProposalCreated'} <= {e.type for e in view.r.S.bus.log()}


@pytest.mark.asyncio
async def test_real_story_card_serves_only_configured_connector_image(live_root):
    root, _, instagram = live_root
    cfg = live_config(root=root, data_dir=root / 'data/live')
    cfg.stories.vision = False
    story_dir = instagram / 'stories' / 'friend'; story_dir.mkdir(parents=True)
    image_path = story_dir / 'story.png'; image_path.write_bytes(b'fixture-image')
    secret = root / 'outside.png'; secret.write_bytes(b'not-allowed')
    async with open_live(cfg, 0, start_worker=False) as view:
        source = {'kind': 'story', 'person_id': 'p_friend', 'when': '오늘', 'text': '가상 스토리', 'image': str(image_path)}
        blocked = {**source, 'image': str(secret)}
        assert view._card(blocked, {}, str)['image'] == ''
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(view, asyncio.get_running_loop()))
        view.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            card = view._card(source, {}, str)
            body = await asyncio.to_thread(lambda: urlopen(card['image']).read())
            assert body == b'fixture-image'
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close(); thread.join()


@pytest.mark.asyncio
async def test_real_runtime_shutdown_cancels_handlers_and_requeues_event(live_root):
    root, _, _ = live_root
    cfg = live_config(root=root, data_dir=root / 'data/live')
    cfg.stories.vision = False
    async with open_live(cfg, 0, start_worker=False) as view:
        runtime = view.r.m.runtime
        started, cleaned = asyncio.Event(), asyncio.Event()
        async def slow(_):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
        runtime.register('human_modeling', slow, 1)
        runner = asyncio.create_task(runtime.run_forever(lambda: None, 1))
        await asyncio.wait_for(started.wait(), timeout=2)
        runner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await runner
        assert cleaned.is_set()
        row = view.r.S.db.one("SELECT status FROM deliveries WHERE consumer='human_modeling' ORDER BY rowid LIMIT 1")
        assert row['status'] == 'PENDING'


def test_real_mode_simulator_notifications_are_explicit_opt_in(live_root, monkeypatch):
    root, _, _ = live_root
    monkeypatch.delenv('MINDY_SIMULATOR_PUSH', raising=False)
    assert live_config(root=root).adapters.notifier == 'log'
    monkeypatch.setenv('MINDY_SIMULATOR_PUSH', '1')
    cfg = live_config(root=root)
    assert cfg.adapters.notifier == 'simulator'
    assert cfg.notification.lockscreen_generic is True


def test_live_web_configuration_keeps_real_browser_and_drops_mock_sources(live_root):
    root, kakao, _ = live_root
    text = make_setup_text(sources=['kakao'], kakao_dir=str(kakao),
                           people=[{'id': 'p_friend', 'name': '가상친구', 'kakao': 'friend'}],
                           web_url='https://example.com/search?q={query}')
    (root / 'config/adapters.local.toml').write_text(text, encoding='utf-8')
    cfg = live_config(root=root, data_dir=root / 'data/live')
    assert set(cfg.sources) == {'real_web'}
    assert cfg.sources['real_web'].adapter == 'browser'
    assert cfg.sources['real_web'].allowed_origins == ['https://example.com']
