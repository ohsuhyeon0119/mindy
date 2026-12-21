from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest
import json

from mindy.adapters.browser import BrowserSource
from mindy.config import SourceSpec
from mindy.config import load_config
from mindy.core.clock import VirtualClock
from mindy.services import build_services
from mindy.agents.tools import fetch_item, search_source
from mindy.agents.voice import resolve_refs


def _chrome():
    for p in (Path.home() / 'Library/Caches/ms-playwright').glob('chromium-*/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'):
        if p.is_file():
            return str(p)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            path = Path(pw.chromium.executable_path)
            return str(path) if path.is_file() else ''
    except Exception:
        return ''


@contextmanager
def _fixture_site():
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_POST(self):
            calls.append(('POST', self.path))
            self.send_response(200); self.end_headers()
        def do_GET(self):
            calls.append(('GET', self.path))
            p = urlsplit(self.path)
            if p.path == '/':
                html = '<form action="/results" method="get"><input name="q"><button type="submit">찾기</button></form><script>fetch("/change", {method:"POST"}).catch(()=>{})</script>'
            elif p.path == '/results':
                q = parse_qs(p.query).get('q', [''])[0]
                html = f'<title>Results</title><a class="result" href="/news/1">{q} 공연 소식</a><a class="result" href="https://example.org/out">외부 링크</a>'
            elif p.path == '/news/1':
                html = '<title>공연 공고</title><main>서울 공연이 열립니다.</main>'
            else:
                self.send_response(404); self.end_headers(); return
            data = html.encode()
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(data)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    t = Thread(target=server.serve_forever, daemon=True); t.start()
    try: yield f'http://127.0.0.1:{server.server_port}', calls
    finally: server.shutdown(); server.server_close(); t.join()


def test_browser_actually_uses_search_form_and_reads_page_from_event_loop(tmp_path):
    executable = _chrome()
    if not executable:
        pytest.skip('Install Playwright Chromium to run the browser integration test')
    with _fixture_site() as (origin, calls):
        spec = SourceSpec(name='local_browser', adapter='browser', kind='search', collection='', description='로컬 테스트',
                          search_url=origin+'/', allowed_origins=[origin], search_input_selector='input[name=q]',
                          search_submit_selector='button', result_selector='a.result', browser_executable=executable)
        source = BrowserSource(spec)
        async def use_from_async():
            return source.search('포스트 말론', datetime.now(timezone.utc))
        items = asyncio.run(use_from_async())
        assert len(items) == 1 and items[0].title == '포스트 말론 공연 소식'
        assert items[0].id.startswith('url_') and ':' not in items[0].id
        assert any(p.startswith('/results?') and 'q=' in p for m, p in calls if m == 'GET')
        article = source.fetch(items[0].id, datetime.now(timezone.utc))
        assert article.title == '공연 공고' and '서울 공연' in article.body
        cfg = load_config(data_dir=tmp_path)
        services = build_services(cfg, VirtualClock(datetime(2026, 12, 22, tzinfo=timezone.utc)))
        try:
            services.sources['local_browser'] = source
            via_tool = json.loads(search_source(services)(source='local_browser', query='포스트 말론'))
            assert via_tool[0]['title'] == '포스트 말론 공연 소식'
            body = json.loads(fetch_item(services)(source='local_browser', item_id=via_tool[0]['item_id']))
            assert '서울 공연' in body['body']
            resolved, missing = resolve_refs(services, [f"local_browser:{via_tool[0]['item_id']}"])
            assert not missing and resolved[0]['url'].endswith('/news/1')
        finally:
            services.db.close()
        assert source.fetch('https://example.org/out', datetime.now(timezone.utc)) is None
        assert not any(method == 'POST' for method, _ in calls)


def test_browser_rejects_unapproved_or_insecure_origins():
    with pytest.raises(ValueError):
        BrowserSource(SourceSpec(name='x', adapter='browser', kind='search', collection='', description='x',
                                 search_url='http://example.org/?q={query}', allowed_origins=['http://example.org']))
    with pytest.raises(ValueError):
        BrowserSource(SourceSpec(name='x', adapter='browser', kind='search', collection='', description='x',
                                 search_url='https://example.org/?q={query}', allowed_origins=['https://other.example']))
