"""Optional real-source runtime and local iOS API. Mock replay remains separate."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import threading
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from mindy.app import open_mindy
from mindy.config import load_config
from mindy.core.clock import SystemClock
from mindy.harness.console import Console

ROOT = Path(__file__).resolve().parents[1]
LOCAL_CONFIG = ROOT / 'config' / 'adapters.local.toml'


def _q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def make_setup_text(*, sources: list[str], kakao_dir: str = '', instagram_dir: str = '',
                    refresh_command: str = '', people: list[dict], web_url: str = '') -> str:
    """Build an explicit local config; no credentials or personal data are bundled."""
    if not people or not (set(sources) & {'kakao', 'instagram'}):
        raise ValueError('한 명 이상의 사람과 카카오톡 또는 Instagram 소스를 지정해야 합니다.')
    if len(sources) != len(set(sources)) or set(sources) - {'kakao', 'instagram'}:
        raise ValueError('소스는 kakao와 instagram 중에서 선택해야 합니다.')
    seen = set()
    for person in people:
        pid, name = person.get('id', ''), person.get('name', '').strip()
        if not re.fullmatch(r'p_[A-Za-z0-9_]+', pid) or pid == 'p_me' or pid in seen or not name:
            raise ValueError('사람 ID는 중복 없는 p_영문숫자 형식이어야 하고 이름이 필요합니다.')
        seen.add(pid)
    lines = ['# 개인 설정입니다. 저장소에 추가하지 마세요.', '[adapters]',
             'message_sources = [' + ', '.join(_q(x) for x in sources) + ']', '']
    for p in people:
        lines += [f'[people.{p["id"]}]', 'display_name = ' + _q(p['name'].strip()),
                  'relation = ' + _q(p.get('relation', '').strip()), '']
    if 'kakao' in sources:
        if not Path(kakao_dir).is_absolute():
            raise ValueError('카카오톡 데이터 폴더는 절대 경로여야 합니다.')
        lines += ['[external_inputs.kakao]', 'directory = ' + _q(kakao_dir)]
        if refresh_command:
            if not Path(refresh_command).is_absolute():
                raise ValueError('카카오톡 읽기 명령은 절대 경로여야 합니다.')
            lines.append('refresh_command = ' + _q(refresh_command))
        lines += ['[external_inputs.kakao.rooms]']
        aliases = set()
        for p in people:
            alias = p.get('kakao', '').strip()
            if alias:
                if not re.fullmatch(r'[A-Za-z0-9_-]+', alias) or alias in aliases:
                    raise ValueError('카카오톡 별칭은 중복 없는 영문, 숫자, _, -만 사용합니다.')
                aliases.add(alias)
                lines.append(_q(alias) + ' = ' + _q(p['id']))
        if not aliases:
            raise ValueError('카카오톡 대화방을 하나 이상 연결해야 합니다.')
        lines.append('')
    if 'instagram' in sources:
        if not Path(instagram_dir).is_absolute():
            raise ValueError('Instagram 데이터 폴더는 절대 경로여야 합니다.')
        lines += ['[external_inputs.instagram]', 'directory = ' + _q(instagram_dir),
                  '[external_inputs.instagram.dm_threads]']
        threads, users = set(), set()
        for p in people:
            thread = p.get('instagram_dm', '').strip()
            if thread:
                if not re.fullmatch(r'[0-9]+', thread) or thread in threads:
                    raise ValueError('Instagram 대화 ID는 중복 없는 숫자여야 합니다.')
                threads.add(thread)
                lines.append(_q(thread) + ' = ' + _q(p['id']))
        lines += ['[external_inputs.instagram.story_users]']
        for p in people:
            user = p.get('instagram_story', '').strip()
            if user:
                if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._]{0,59}', user) or user in users:
                    raise ValueError('Instagram 사용자 이름이 올바르지 않거나 중복됩니다.')
                users.add(user)
                lines.append(_q(user) + ' = ' + _q(p['id']))
        if not threads and not users:
            raise ValueError('Instagram DM 또는 스토리 대상을 하나 이상 연결해야 합니다.')
        lines.append('')
    if web_url:
        from mindy.adapters.browser import _origin
        if '{query}' not in web_url:
            raise ValueError('검색 주소에는 {query}가 필요합니다.')
        origin = _origin(web_url.replace('{query}', 'test'))
        lines += ['[sources.real_web]', 'adapter = "browser"', 'kind = "search"', 'collection = ""',
                  'description = "사용자가 허용한 웹 검색"', 'label = "웹 검색"',
                  'search_url = ' + _q(web_url), 'allowed_origins = [' + _q(origin) + ']', '']
    return '\n'.join(lines) + '\n'


def setup_interactive(path: Path = LOCAL_CONFIG) -> None:
    if path.exists():
        raise FileExistsError(f'이미 설정이 있습니다: {path}. 기존 파일을 직접 편집하세요.')
    print('실제 데이터 연결 설정입니다. 개인 설정은 로컬에만 저장됩니다.')
    src = input('사용할 소스 (kakao, instagram 또는 kakao,instagram): ').strip()
    sources = [x.strip().lower() for x in src.split(',') if x.strip()]
    kd = input('카카오톡 데이터 폴더 절대 경로: ').strip() if 'kakao' in sources else ''
    refresh = input('카카오톡 읽기 명령 절대 경로 (기존 파일만 읽으려면 Enter): ').strip() if 'kakao' in sources else ''
    ig = input('Instagram receiver의 home 폴더 절대 경로: ').strip() if 'instagram' in sources else ''
    people = []
    while True:
        pid = input('사람 ID (예: p_friend): ').strip()
        person = {'id': pid, 'name': input('표시 이름: ').strip(), 'relation': input('관계 (예: 친구): ').strip()}
        if 'kakao' in sources:
            person['kakao'] = input('카카오톡 커넥터 방 별칭 (없으면 Enter): ').strip()
        if 'instagram' in sources:
            person['instagram_dm'] = input('Instagram DM 숫자 ID (없으면 Enter): ').strip()
            person['instagram_story'] = input('Instagram 스토리 사용자 이름 (없으면 Enter): ').strip()
        people.append(person)
        if input('사람을 더 추가할까요? (y/N): ').strip().lower() != 'y':
            break
    web = input('웹 검색 주소 ({query} 포함, 사용하지 않으면 Enter): ').strip()
    for label, folder in (('카카오톡', kd), ('Instagram', ig)):
        if folder and not Path(folder).expanduser().is_dir():
            raise ValueError(f'{label} 데이터 폴더가 없습니다: {folder}')
    if refresh and not Path(refresh).expanduser().is_file():
        raise ValueError(f'카카오톡 읽기 명령을 찾을 수 없습니다: {refresh}')
    text = make_setup_text(sources=sources, kakao_dir=kd, instagram_dir=ig,
                           refresh_command=refresh, people=people, web_url=web)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation preserves any existing personal configuration.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'설정을 저장했습니다: {path}')
    print('수집 대상과 경로를 확인한 뒤 python -m mindy.live serve 로 시작하세요.')


def live_config(root: Path = ROOT, data_dir: Path | None = None):
    # Running this dedicated command is the explicit opt-in. Mock runners force it off.
    cfg = load_config(root=root, data_dir=data_dir or root / 'data' / 'live', use_local_adapters=True)
    cfg.adapters.message_sources = [x for x in cfg.adapters.message_sources if x not in ('queue', 'stories')]
    if not cfg.adapters.message_sources or set(cfg.adapters.message_sources) - {'kakao', 'instagram'}:
        raise ValueError('실제 모드에는 설정된 kakao 또는 instagram 소스가 필요합니다.')
    if not cfg.live_people:
        raise ValueError('실제 모드에 등록된 사람이 없습니다. python -m mindy.live setup 을 실행하세요.')
    for pid, person in cfg.live_people.items():
        if not re.fullmatch(r'p_[A-Za-z0-9_]+', pid) or pid == 'p_me' or not person.display_name.strip():
            raise ValueError(f'사람 설정이 올바르지 않습니다: {pid}')
    # Do not allow stale demo listings, demo bookings, or demo calendar in real mode.
    cfg.sources = {name: spec for name, spec in cfg.sources.items() if spec.adapter == 'browser'}
    cfg.adapters.booking = 'unavailable'
    cfg.adapters.calendar = 'unavailable'
    cfg.adapters.notifier = 'simulator' if os.environ.get('MINDY_SIMULATOR_PUSH') == '1' else 'log'
    if cfg.adapters.notifier == 'simulator' and os.environ.get('MINDY_SIMULATOR_PUSH_SHOW_DETAILS') == '1':
        cfg.notification.lockscreen_generic = False
    return cfg


def register_people(S) -> None:
    # Configured person IDs are explicit and stable across restarts. Do not infer
    # identity from a room name or auto-register unselected contacts.
    selected = set(S.cfg.live_people)
    mappings = []
    for source in S.cfg.adapters.message_sources:
        if source == 'kakao':
            mappings.extend(S.cfg.external_inputs.kakao.rooms.values())
        elif source == 'instagram':
            mappings.extend(S.cfg.external_inputs.instagram.dm_threads.values())
            mappings.extend(S.cfg.external_inputs.instagram.story_users.values())
    if not mappings or any(person not in selected for person in mappings):
        raise ValueError('모든 수집 대상은 [people]에 등록한 사람 ID를 사용해야 합니다.')
    for pid, person in S.cfg.live_people.items():
        fields = person.model_dump(exclude_none=True)
        existing = S.people.get(pid)
        if existing is None or any(existing.get(k) != v for k, v in fields.items()):
            S.inbox.profile(pid, **fields)


class LiveView(Console):
    def __init__(self, mindy, port: int):
        super().__init__(port)
        self.r = SimpleNamespace(S=mindy.S, m=mindy, clock=mindy.S.clock)
        self._images: dict[str, Path] = {}

    def app_state(self) -> dict:
        state = super().app_state()
        S = self.r.S
        # Demo screen IDs are not identities in real mode.
        for proposal in state['proposals']:
            stored = S.proposals.get(proposal['id'])
            if stored:
                proposal['person_app_id'] = stored['person_id']
        people = []
        for person in S.people.list():
            wiki = S.wiki.root / 'people' / f"{person['person_id']}.md"
            memory = S.privacy.decode(wiki.read_text(encoding='utf-8')) if wiki.is_file() else ''
            pid = person['person_id']
            channels = []
            if 'kakao' in S.cfg.adapters.message_sources and pid in S.cfg.external_inputs.kakao.rooms.values():
                channels.append('kakao')
            ig = S.cfg.external_inputs.instagram
            if 'instagram' in S.cfg.adapters.message_sources and (pid in ig.dm_threads.values() or pid in ig.story_users.values()):
                channels.append('instagram')
            last = S.db.one("SELECT source FROM messages WHERE person_id=? AND kind='message' ORDER BY seq DESC LIMIT 1", (pid,))
            messenger = last['source'] if last and last['source'] in channels else (channels[0] if channels else '')
            people.append({'id': person['person_id'], 'name': person['display_name'],
                           'relation': person.get('relation') or '', 'memory': memory, 'messenger': messenger})
        # No demo receipts, calendar entries, browser replays or approvals in real mode.
        state.update({'mode': 'real', 'people': people, 'bookings': [], 'calendar': [], 'browser': {}, 'approvals': []})
        return state

    def _card(self, source, people, dec):
        card = super()._card(source, people, dec)
        if source.get('kind') == 'story' and source.get('image'):
            path = Path(source['image']).resolve()
            root = Path(self.r.S.cfg.external_inputs.instagram.directory).resolve() / 'stories'
            if path.is_relative_to(root) and path.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
                key = hashlib.sha256(str(path).encode()).hexdigest()
                self._images[key] = path
                card['image'] = f'http://127.0.0.1:{self.port}/api/story/{key}'
            else:
                card['image'] = ''
        return card

    async def live_act(self, kind: str, arg) -> None:
        S = self.r.S
        if kind == 'name':
            name = str(arg).strip()
            if not name:
                raise ValueError('이름을 입력하세요.')
            S.prefs.set('user_name', name)
        elif kind == 'chat':
            S.inbox.user_message(str(arg['session']), str(arg['text']))
        elif kind == 'choose':
            S.inbox.choose(str(arg['proposal']), str(arg['ref']))
        elif kind == 'reject':
            S.inbox.reject(str(arg['proposal']), str(arg.get('reason', '')))
        elif kind == 'approval':
            raise ValueError('실제 예약 연동은 아직 지원하지 않습니다.')
        else:
            raise ValueError('실제 모드에서 지원하지 않는 동작입니다.')


@asynccontextmanager
async def open_live(cfg, port: int, *, start_worker: bool = True):
    async with open_mindy(cfg, SystemClock(cfg.runtime.timezone)) as mindy:
        register_people(mindy.S)
        view = LiveView(mindy, port)
        worker = asyncio.create_task(mindy.serve()) if start_worker else None
        view.worker = worker
        try:
            yield view
        finally:
            if worker:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)


def make_handler(view: LiveView, loop: asyncio.AbstractEventLoop):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, content_type='application/json; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/api/app':
                self.send(200, json.dumps(view.app_state(), ensure_ascii=False).encode())
            elif path == '/api/remote/mindy':
                self.send(200, b'{"urls":[]}')
            elif path.startswith('/api/story/'):
                key = path.rsplit('/', 1)[-1]
                image = view._images.get(key)
                if not image or not image.is_file():
                    return self.send(404, b'{}')
                typ = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}[image.suffix.lower()]
                self.send(200, image.read_bytes(), typ)
            else:
                self.send(404, b'{}')

        def do_POST(self):
            if urlsplit(self.path).path != '/api/act':
                return self.send(404, b'{}')
            origin = self.headers.get('Origin')
            if origin and origin not in (f'http://localhost:{view.port}', f'http://127.0.0.1:{view.port}'):
                return self.send(403, b'{}')
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 65536:
                    raise ValueError('요청 크기가 올바르지 않습니다.')
                body = json.loads(self.rfile.read(size))
                fut = asyncio.run_coroutine_threadsafe(view.live_act(body['kind'], body.get('arg')), loop)
                fut.result(timeout=5)
                self.send(200, b'{"ok":true}')
            except Exception as exc:
                self.send(400, json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False).encode())
    return Handler


async def serve(port: int) -> None:
    cfg = live_config()
    cfg.web.base_url = f'http://127.0.0.1:{port}'
    os.environ['LANGSMITH_PROJECT'] = f'{cfg.tracing.project}-live'
    async with open_live(cfg, port) as view:
        server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(view, asyncio.get_running_loop()))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f'실제 데이터 모드: http://127.0.0.1:{port}', flush=True)
        print('선택한 대화와 스토리가 모델로 전송될 수 있으며 API 비용이 발생합니다.', flush=True)
        print('실제 예약과 캘린더 연동은 지원하지 않습니다. 종료: Ctrl+C', flush=True)
        try:
            await view.worker
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


def main() -> None:
    parser = argparse.ArgumentParser(description='Mindy 실제 데이터 모드')
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('setup', help='개인 연결 설정 만들기')
    p = sub.add_parser('serve', help='실제 데이터 런타임과 iOS API 실행')
    p.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    try:
        if args.action == 'setup':
            setup_interactive()
        else:
            asyncio.run(serve(args.port))
    except (ValueError, FileExistsError) as exc:
        print(f'설정 오류: {exc}', file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == '__main__':
    main()
