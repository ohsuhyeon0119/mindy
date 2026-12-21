// Guards the reader's two promises:
//   1. read-only  — two allowlisted GETs, two allowed clicks, no typing
//   2. read-first — unread conversations and unseen stories are never opened or requested
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (path) => readFileSync(join(root, path), 'utf8');
const content = (name) => `reader/content/${name}.js`;

function load(files, globals) {
  const ctx = vm.createContext({ URL, console, setTimeout, Date, Promise, ...globals });
  for (const f of files) vm.runInContext(read(f), ctx, { filename: f });
  return ctx;
}
const get = (ctx, name) => vm.runInContext(name, ctx);

// ---------- 1. gateway ----------
{
  const calls = [];
  const ctx = load([content('readonly')], {
    document: { cookie: 'csrftoken=t; ds_user_id=111' },
    fetch: (url, init) => { calls.push({ url, init }); return Promise.resolve({ status: 200, text: () => Promise.resolve('{}') }); },
  });
  const api = get(ctx, 'ReadOnlyApi');
  const base = 'https://www.instagram.com';

  for (const ok of ['/api/v1/feed/reels_tray/', '/api/v1/media/4049258245259575123/info/']) {
    assert.equal(api.isAllowed(base + ok), true, ok);
  }
  const blocked = [
    '/api/v1/media/123/like/',
    '/api/v1/media/123/info/../like/',
    '/api/v1/media/123_456/info/',
    '/api/v1/media/seen/',
    '/api/v1/stories/reel/seen',
    '/api/v1/direct_v2/inbox/',
    '/api/v1/direct_v2/threads/123/items/456/seen/',
    '/api/v1/feed/reels_media/',
    '/graphql/query',
    '/api/graphql',
  ];
  for (const path of blocked) {
    assert.equal(api.isAllowed(base + path), false, path);
    await assert.rejects(() => api.get(path), /ReadOnlyApi: blocked/, path);
  }
  for (const url of ['https://i.instagram.com/api/v1/feed/reels_tray/', 'https://www.instagram.com.evil.example/api/v1/feed/reels_tray/', 'http://www.instagram.com/api/v1/feed/reels_tray/']) {
    assert.equal(api.isAllowed(url), false, url);
  }
  assert.equal(calls.length, 0, 'a blocked request reached the network');

  await api.get('/api/v1/feed/reels_tray/');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].init.method, 'GET');
  assert.equal('body' in calls[0].init, false);
}

// ---------- 1b. no other way out, no other way to act ----------
{
  const dir = 'reader/content';
  const count = (src, re) => (src.match(re) || []).length;
  for (const file of readdirSync(join(root, dir))) {
    const src = read(`${dir}/${file}`);
    assert.equal(count(src, /\bfetch\s*\(/g), file === 'readonly.js' ? 1 : 0, `${file}: network call outside the gateway`);
    assert.equal(count(src, /\.click\s*\(/g), file === 'screen.js' ? 2 : 0, `${file}: unexpected click`);
    assert.doesNotMatch(src, /new XMLHttpRequest|sendBeacon|WebSocket|importScripts|\beval\s*\(/, `${file}: another network or code path`);
    assert.doesNotMatch(src, /method:\s*['"](POST|PUT|PATCH|DELETE)['"]/i, `${file}: write method`);
    assert.doesNotMatch(
      src,
      /dispatchEvent|KeyboardEvent|InputEvent|execCommand|\.focus\s*\(|\.submit\s*\(|\.value\s*=|contentEditable|\.textContent\s*=|innerHTML\s*=|setRangeText/,
      `${file}: can type or alter the page`
    );
  }
  const screen = read(content('screen'));
  assert.match(screen, /if \(!verdict\.readable\) return false;\s*row\.click\(\);/, 'the row click must sit behind the read check');
  assert.match(screen, /const INBOX_LINK = 'a\[href="\/direct\/inbox\/"\]';/);
  assert.match(screen, /const link = document\.querySelector\(INBOX_LINK\);\s*if \(!link\) return false;\s*link\.click\(\);/);

  const bg = read('reader/background.js');
  assert.equal(count(bg, /\bfetch\s*\(/g), 1);
  assert.match(bg, /fetch\(RECEIVER_URL,/);
  assert.match(bg, /const RECEIVER_URL = 'http:\/\/127\.0\.0\.1:47815\/ingest';/);
  assert.doesNotMatch(bg, /tabs\.create|tabs\.update|windows\.create/, 'the extension must not open or steer tabs');

  const manifest = JSON.parse(read('reader/manifest.json'));
  assert.deepEqual(manifest.permissions, ['scripting', 'storage', 'alarms']);
  assert.deepEqual(manifest.host_permissions, ['https://www.instagram.com/*', 'http://127.0.0.1:47815/*']);
}

// ---------- 2. policy ----------
{
  const P = get(load([content('policy')], {}), 'ReadPolicy');

  const row = (over) => ({
    title: 'friend', preview: 'see you', weights: [400, 400, 400],
    titleColor: 'rgb(245, 245, 245)', previewColor: 'rgb(168, 168, 168)', unreadDots: 0, ...over,
  });
  assert.equal(P.rowVerdict(row({})).readable, true);
  for (const over of [
    { weights: [600, 600, 400] },                 // bold = unread
    { weights: [400, 700, 400] },
    { previewColor: 'rgb(245, 245, 245)' },       // preview not muted
    { unreadDots: 1 },
    { weights: [400] },                           // unknown layout
    { weights: [400, NaN] },
    { weights: undefined },
    { title: '' },
    { preview: undefined },
    { titleColor: '' },
    { unreadDots: undefined },
  ]) {
    assert.equal(P.rowVerdict(row(over)).readable, false, JSON.stringify(over));
  }
  assert.equal(P.rowVerdict(null).readable, false);

  const ME = '111';
  const reel = (over) => ({ id: '555', reel_type: 'user_reel', seen: 1700, latest_reel_media: 1700, ...over });
  assert.deepEqual({ ...P.reelVerdict(reel({}), ME) }, { readable: true, reason: 'ok', cutoffTs: 1700 });
  assert.equal(P.reelVerdict(reel({ seen: 1699 }), ME).reason, 'partly_seen');
  assert.equal(P.reelVerdict(reel({ seen: 0 }), ME).reason, 'unseen');
  assert.equal(P.reelVerdict(reel({ seen: undefined }), ME).reason, 'no_seen_state');
  assert.equal(P.reelVerdict(reel({ latest_reel_media: undefined }), ME).reason, 'no_seen_state');
  assert.equal(P.reelVerdict(reel({ reel_type: undefined }), ME).reason, 'not_user_reel');
  assert.equal(P.reelVerdict(reel({ reel_type: 'ad_reel' }), ME).reason, 'not_user_reel');
  assert.equal(P.reelVerdict(reel({ id: 'highlight:1' }), ME).reason, 'not_user_reel');
  assert.equal(P.reelVerdict(reel({ id: '111' }), ME).reason, 'own_story');

  assert.equal(P.isSeenStory({ product_type: 'story', taken_at: 1700 }, 1700), true);
  assert.equal(P.isSeenStory({ product_type: 'story', taken_at: 1701 }, 1700), false);
  assert.equal(P.isSeenStory({ product_type: 'feed', taken_at: 1600 }, 1700), false);
  assert.equal(P.isSeenStory({ product_type: 'story' }, 1700), false);
  assert.equal(P.isSeenStory(null, 1700), false);
}

// ---------- 3. a full run with a fake screen and fake Instagram ----------
{
  const requested = [];
  const clicked = [];
  const batches = [];
  const stored = {};
  const page = { path: '/', open: null };

  const rows = [
    { title: 'read friend', preview: 'old news', read: true },
    { title: 'unread friend', preview: 'NEW', read: false },
    { title: 'chatty friend', preview: 'hello', read: true, changesWhileOpen: true },
  ];

  const Screen = {
    onInbox: () => page.path === '/direct/inbox/',
    openThreadId: () => (page.open ? '900' + rows.indexOf(page.open) : null),
    listRows: () => (page.path.startsWith('/direct/') ? rows : []),
    rowFacts: (r) => ({
      title: r.title, preview: r.preview,
      weights: r.read ? [400, 400, 400] : [600, 600, 400],
      titleColor: 'a', previewColor: r.read ? 'b' : 'a', unreadDots: r.read ? 0 : 1,
    }),
    findRow: (title) => rows.find(r => r.title === title) || null,
    openReadRow: (r) => {
      clicked.push(r.title);
      page.open = r; page.path = '/direct/t/x/';
      if (r.changesWhileOpen) { r.preview = 'a brand new message'; r.read = false; }
      return true;
    },
    backToInbox: () => { page.open = null; page.path = '/direct/inbox/'; return true; },
    messageArticles: () => (page.open ? [1, 2] : []),
    scrollToOlder: () => false,
    scrollInboxList: () => false,
    readOpenThread: () => [{ sender: 'me', kind: 'text', text: 'hi', links: [], timeLabel: '' }, { sender: 'friend', kind: 'text', text: page.open.preview, links: [], timeLabel: '' }],
  };

  const BIG = '4049258245259575123'; // not exactly representable as a number
  const tray = `{"tray":[
    {"id":"10","reel_type":"user_reel","user":{"username":"seen_all"},"seen":500,"latest_reel_media":500,"media_ids":[${BIG},4049258245259575999]},
    {"id":"20","reel_type":"user_reel","user":{"username":"seen_some"},"seen":400,"latest_reel_media":500,"media_ids":[1]},
    {"id":"30","reel_type":"user_reel","user":{"username":"seen_none"},"seen":0,"latest_reel_media":500,"media_ids":[2]}
  ]}`;
  const fetchStub = (url) => {
    const path = new URL(url).pathname;
    requested.push(path);
    const body = path === '/api/v1/feed/reels_tray/' ? tray
      : path === `/api/v1/media/${BIG}/info/` ? '{"items":[{"product_type":"story","taken_at":500,"media_type":1}]}'
      : '{"items":[{"product_type":"story","taken_at":501,"media_type":1}]}'; // posted after the seen mark
    return Promise.resolve({ status: 200, text: () => Promise.resolve(body) });
  };

  const chrome = {
    storage: { local: {
      get: (k) => Promise.resolve({ [k]: stored[k] }),
      set: (o) => { Object.assign(stored, JSON.parse(JSON.stringify(o))); return Promise.resolve(); },
    } },
    runtime: { sendMessage: (m) => {
      if (m.type === 'WAIT') return Promise.resolve(true);
      batches.push(m.batch);
      return Promise.resolve({ ok: true });
    } },
  };

  const ctx = load([content('readonly'), content('policy'), content('stories')], {
    fetch: fetchStub, chrome, window: {}, document: { cookie: 'csrftoken=t; ds_user_id=111', hidden: false },
  });
  ctx.Screen = Screen;
  vm.runInContext(read(content('sync')), ctx, { filename: 'sync.js' });
  const reader = get(ctx, 'IgReader');

  const summary = await reader.run({ manual: true });
  assert.equal(summary.ok, true, summary.error);

  assert.deepEqual(clicked, ['read friend', 'chatty friend'], 'an unread conversation was opened');
  const dms = batches.filter(b => b.kind === 'dm');
  assert.equal(dms.length, 1, 'a conversation that changed while open was kept');
  assert.equal(dms[0].thread.title, 'read friend');
  assert.deepEqual({ ...summary.dm.skipped }, { unread: 1, changed_while_open: 1 });
  assert.equal(page.open, null, 'a conversation was left open');

  assert.deepEqual(requested, ['/api/v1/feed/reels_tray/', `/api/v1/media/${BIG}/info/`, '/api/v1/media/4049258245259575999/info/'], 'an unseen story was requested, or an id was rounded');
  const story = batches.filter(b => b.kind === 'story');
  assert.equal(story.length, 1);
  assert.deepEqual(Array.from(story[0].stories, s => s.id), [BIG], 'a story newer than the seen mark was kept');
  assert.deepEqual({ ...summary.stories.skipped }, { partly_seen: 1, unseen: 1 });

  // Second run: nothing changed, so nothing is opened or fetched again.
  clicked.length = 0; requested.length = 0; batches.length = 0;
  const again = await reader.run({ manual: true });
  assert.deepEqual(clicked, [], 'an unchanged conversation was reopened');
  assert.deepEqual(requested, ['/api/v1/feed/reels_tray/']);
  assert.equal(again.dm.unchanged, 1);

  // An automatic run leaves a visible tab's screen alone.
  clicked.length = 0;
  rows[0].preview = 'something new that was read elsewhere';
  const auto = await reader.run({ manual: false });
  assert.equal(auto.dm.ran, false);
  assert.deepEqual(clicked, []);
}

// ---------- 4. receiver ----------
{
  const { isAllowedOrigin, isMediaUrl, mergeMessages, storeDm, storeStories } = await import('../receiver/server.mjs');

  assert.equal(isAllowedOrigin('chrome-extension://abcdefghijklmnop'), true);
  for (const bad of [undefined, 'null', 'https://evil.example', 'http://127.0.0.1:47815', 'chrome-extension://abc/evil']) {
    assert.equal(isAllowedOrigin(bad), false, String(bad));
  }
  assert.equal(isMediaUrl('https://scontent-ssn1-1.cdninstagram.com/v/a.jpg?x=1'), true);
  for (const bad of ['http://scontent.cdninstagram.com/a.jpg', 'https://cdninstagram.com.evil.example/a.jpg', 'https://127.0.0.1/a.jpg', 'file:///etc/passwd', '']) {
    assert.equal(isMediaUrl(bad), false, bad);
  }

  const m = (sender, text) => ({ sender, kind: 'text', text, links: [], timeLabel: '' });
  const texts = (r) => r.messages.map(x => x.kind === 'gap' ? '<gap>' : x.text);
  const a = [m('me', '1'), m('you', '2'), m('me', '3')];
  assert.deepEqual(texts(mergeMessages([], a, 't')), ['1', '2', '3']);
  assert.equal(mergeMessages(a, a, 't').added, 0);
  assert.deepEqual(texts(mergeMessages(a, [m('you', '2'), m('me', '3'), m('you', '4')], 't')), ['1', '2', '3', '4']);
  assert.deepEqual(texts(mergeMessages(a, [m('me', '3'), m('you', '4'), m('you', '5')], 't')), ['1', '2', '3', '4', '5']);
  assert.deepEqual(texts(mergeMessages(a, [m('you', '8'), m('me', '9')], 't')), ['1', '2', '3', '<gap>', '8', '9']);
  // same text from a different sender is a different message
  assert.deepEqual(texts(mergeMessages(a, [m('you', '3'), m('me', '4')], 't')), ['1', '2', '3', '<gap>', '3', '4']);

  const home = mkdtempSync(join(tmpdir(), 'ig-receiver-'));
  try {
    const batch = { kind: 'dm', thread: { id: '42', title: 'friend' }, messages: a };
    assert.equal(storeDm(batch, home).added, 3);
    assert.equal(storeDm(batch, home).added, 0, 'messages were stored twice');
    assert.equal(JSON.parse(readFileSync(join(home, 'dm', '42.json'), 'utf8')).messages.length, 3);
    assert.throws(() => storeDm({ thread: { id: '../../x' }, messages: [] }, home), /bad thread id/);

    const downloads = [];
    const fakeDownload = async (url, target) => { downloads.push({ url, target }); return true; };
    const stories = { kind: 'story', user: { id: '10', username: '../../etc' }, stories: [
      { id: '4049258245259575123', takenAt: 500, mediaType: 'photo', imageUrl: 'https://x.cdninstagram.com/a.jpg', videoUrl: '' },
    ] };
    assert.equal((await storeStories(stories, home, fakeDownload)).added, 1);
    assert.equal((await storeStories(stories, home, fakeDownload)).added, 0);
    assert.deepEqual(readdirSync(join(home, 'stories')), ['10'], 'username escaped the stories folder');
    const saved = JSON.parse(readFileSync(join(home, 'stories', '10', '500_4049258245259575123.json'), 'utf8'));
    assert.equal(saved.mediaFile, '500_4049258245259575123.jpg');
    assert.equal('imageUrl' in saved, false);
    assert.equal(downloads.length, 1);
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
}

console.log('reader tests passed');
