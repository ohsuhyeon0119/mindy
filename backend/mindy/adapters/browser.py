"""Opt-in Playwright information source; actual navigation, strictly read-only.

The browser uses a fresh session and sends only GET/HEAD requests to configured
origins. It is an information source, not a generic payment or booking bot.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import base64
import binascii
from datetime import datetime
from urllib.parse import quote_plus, urldefrag, urljoin, urlsplit

from mindy.ports import Item


def _origin(url: str) -> str:
    p = urlsplit(url)
    if not p.hostname or p.username or p.password or p.scheme not in ('http', 'https'):
        raise ValueError('Expected an HTTP(S) URL without credentials')
    if p.scheme == 'http' and p.hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Plain HTTP is permitted only on loopback')
    host = p.hostname.lower()
    if ':' in host:
        host = f'[{host}]'
    port = f':{p.port}' if p.port else ''
    return f'{p.scheme}://{host}{port}'


class BrowserSource:
    def __init__(self, spec):
        if spec.kind != 'search' or not spec.search_url or not spec.allowed_origins or not ('{query}' in spec.search_url or spec.search_input_selector):
            raise ValueError('browser sources require a search URL with {query} or an input selector, and allowed_origins')
        if not 1 <= spec.max_results <= 30 or not 1000 <= spec.timeout_ms <= 60000:
            raise ValueError('Invalid browser result or timeout limit')
        self.name, self.kind, self.description = spec.name, spec.kind, spec.description
        self.label = spec.label or spec.name
        self.search_url, self.result_selector = spec.search_url, spec.result_selector
        self.search_input_selector, self.search_submit_selector = spec.search_input_selector, spec.search_submit_selector
        self.max_results, self.timeout_ms = spec.max_results, spec.timeout_ms
        self.browser_executable = spec.browser_executable
        self.origins = {_origin(u) for u in spec.allowed_origins}
        if _origin(self.search_url.replace('{query}', 'test')) not in self.origins:
            raise ValueError('The search URL must belong to an allowed origin')

    def _allowed(self, url: str) -> bool:
        try:
            return _origin(url) in self.origins
        except (ValueError, TypeError):
            return False

    def _browse(self, url: str, mode: str, query: str = ''):
        if not self._allowed(url):
            raise ValueError('URL is outside the configured browser origins')
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            kwargs = {'headless': True}
            if self.browser_executable:
                kwargs['executable_path'] = self.browser_executable
            browser = pw.chromium.launch(**kwargs)
            try:
                context = browser.new_context(accept_downloads=False)
                def guard(route):
                    request = route.request
                    if request.method not in ('GET', 'HEAD') or not self._allowed(request.url):
                        route.abort()
                    else:
                        route.continue_()
                context.route('**/*', guard)
                page = context.new_page()
                page.set_default_timeout(self.timeout_ms)
                response = page.goto(url, wait_until='domcontentloaded', timeout=self.timeout_ms)
                if not self._allowed(page.url) or response is None or not response.ok:
                    raise ValueError('Browser navigation failed or left the permitted origin')
                if mode == 'search':
                    if self.search_input_selector:
                        field = page.locator(self.search_input_selector).first
                        field.fill(query)
                        if self.search_submit_selector:
                            page.locator(self.search_submit_selector).first.click()
                        else:
                            field.press('Enter')
                        page.wait_for_load_state('domcontentloaded', timeout=self.timeout_ms)
                        if not self._allowed(page.url):
                            raise ValueError('Browser search left the permitted origin')
                    return page.locator(self.result_selector).evaluate_all(
                        '(nodes) => nodes.slice(0, 100).map(n => ({href: n.href, title: (n.innerText || n.textContent || "").trim()}))')
                title = page.title().strip() or page.locator('h1').first.text_content() or ''
                body = page.locator('body').inner_text(timeout=self.timeout_ms)
                return {'url': page.url, 'title': title.strip(), 'body': ' '.join(body.split())[:12000]}
            finally:
                browser.close()

    def _run(self, url: str, mode: str, query: str = ''):
        # Agent tools and the scheduler can be called inside an asyncio loop;
        # Playwright's sync client must own its own thread and event loop.
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(self._browse, url, mode, query).result()

    @staticmethod
    def _id(url: str) -> str:
        # Evidence references use ':' to separate source and ID, so URLs must
        # be encoded into an opaque stable ID that does not contain colons.
        return 'url_' + base64.urlsafe_b64encode(url.encode('utf-8')).decode('ascii').rstrip('=')

    @staticmethod
    def _url(item_id: str) -> str | None:
        if not item_id.startswith('url_') or len(item_id) > 8192:
            return None
        encoded = item_id[4:]
        try:
            return base64.b64decode(encoded + '=' * (-len(encoded) % 4), altchars=b'-_', validate=True).decode('utf-8')
        except (ValueError, binascii.Error, UnicodeError):
            return None

    def search(self, query: str, now: datetime) -> list[Item]:
        del now
        if not query.strip():
            return []
        url = self.search_url.replace('{query}', quote_plus(query))
        found, seen = [], set()
        for row in self._run(url, 'search', query):
            target = urldefrag(urljoin(url, row.get('href') or ''))[0]
            title = ' '.join((row.get('title') or '').split())
            if not title or not self._allowed(target) or target in seen:
                continue
            seen.add(target)
            found.append(Item(source=self.name, id=self._id(target), title=title[:300], url=target, published_at=None, snippet=title[:300]))
            if len(found) >= self.max_results:
                break
        return found

    def fetch(self, item_id: str, now: datetime) -> Item | None:
        del now
        url = self._url(item_id)
        if not url or not self._allowed(url):
            return None
        row = self._run(url, 'fetch')
        return Item(source=self.name, id=item_id, title=row['title'][:300], url=row['url'], published_at=None,
                    snippet=row['body'][:200], body=row['body'])
