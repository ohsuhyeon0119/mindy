/**
 * One sync run: read DMs from the screen, stories through the read-only
 * gateway, and hand new items to the background worker, which forwards them
 * to the local receiver.
 */

/* exported IgReader */
// The background worker may inject these scripts again; keep one instance so
// a running sync is never duplicated.
// eslint-disable-next-line no-var
var IgReader = window.__igReaderInstance || (window.__igReaderInstance = (() => {
  'use strict';

  const browserAPI = typeof browser !== 'undefined' ? browser : chrome;

  const STATE_KEY = 'igReaderState';
  const LAST_RUN_KEY = 'igReaderLastRun';

  const MAX_THREADS = 40;          // conversations looked at per run
  const MAX_LIST_SCROLLS = 3;      // times the conversation list is scrolled for more rows
  const FIRST_READ_SCROLLS = 3;    // older-message loads the first time a conversation is read
  const OPEN_TIMEOUT_MS = 8000;

  let running = false;

  /** Timers are throttled in background tabs, so waits are served by the worker. */
  async function wait(ms) {
    try {
      await browserAPI.runtime.sendMessage({ type: 'WAIT', ms });
    } catch (_) {
      await new Promise(r => setTimeout(r, ms));
    }
  }

  async function waitFor(check, timeoutMs) {
    const end = Date.now() + timeoutMs;
    for (;;) {
      if (check()) return true;
      if (Date.now() >= end) return false;
      await wait(250);
    }
  }

  async function loadState() {
    const got = await browserAPI.storage.local.get(STATE_KEY);
    const s = got[STATE_KEY] || {};
    return { rows: s.rows || {}, reels: s.reels || {} };
  }

  const saveState = state => browserAPI.storage.local.set({ [STATE_KEY]: state });

  async function deliver(batch) {
    let resp;
    try {
      resp = await browserAPI.runtime.sendMessage({ type: 'BATCH', batch });
    } catch (e) {
      return { ok: false, message: e.message || 'background unreachable' };
    }
    return resp && resp.ok ? { ok: true } : { ok: false, message: (resp && resp.message) || 'receiver rejected batch' };
  }

  const bump = (counter, key) => { counter[key] = (counter[key] || 0) + 1; };

  async function syncDms(state, summary) {
    if (!Screen.onInbox()) {
      if (!Screen.backToInbox()) throw new Error('Could not find the messages screen.');
      if (!await waitFor(Screen.onInbox, OPEN_TIMEOUT_MS)) throw new Error('The messages screen did not open.');
    }
    if (!await waitFor(() => Screen.listRows().length > 0, OPEN_TIMEOUT_MS)) return; // empty inbox

    const done = new Set();
    let listScrolls = 0;

    while (done.size < MAX_THREADS) {
      const row = Screen.listRows().find(r => !done.has(Screen.rowFacts(r).title));
      if (!row) {
        if (listScrolls >= MAX_LIST_SCROLLS || !Screen.scrollInboxList()) break;
        listScrolls++;
        await wait(1200);
        continue;
      }

      const before = Screen.rowFacts(row);
      done.add(before.title);

      const verdict = ReadPolicy.rowVerdict(before);
      if (!verdict.readable) {
        bump(summary.dm.skipped, verdict.reason);
        continue;
      }
      if (state.rows[before.title] === before.preview) {
        summary.dm.unchanged++;
        continue;
      }

      if (!Screen.openReadRow(row)) {
        bump(summary.dm.skipped, 'unread');
        continue;
      }
      const opened = await waitFor(() => Screen.openThreadId() && Screen.messageArticles().length > 0, OPEN_TIMEOUT_MS);
      const threadId = Screen.openThreadId();

      let messages = [];
      if (opened) {
        if (state.rows[before.title] === undefined) {
          for (let i = 0; i < FIRST_READ_SCROLLS; i++) {
            const count = Screen.messageArticles().length;
            if (!Screen.scrollToOlder()) break;
            await wait(1200);
            if (Screen.messageArticles().length === count) break;
          }
        }
        messages = Screen.readOpenThread();
      }

      // Was anything new delivered while the conversation was open?
      const afterRow = Screen.findRow(before.title);
      const after = afterRow ? Screen.rowFacts(afterRow) : null;
      const stillSame = !!after && ReadPolicy.rowVerdict(after).readable && after.preview === before.preview;

      Screen.backToInbox();
      await waitFor(Screen.onInbox, OPEN_TIMEOUT_MS);

      if (!opened || !threadId) {
        bump(summary.dm.skipped, 'open_failed');
        continue;
      }
      if (!stillSame) {
        // Do not keep what may include a message the owner has not read.
        bump(summary.dm.skipped, 'changed_while_open');
        continue;
      }

      if (messages.length) {
        const sent = await deliver({ kind: 'dm', thread: { id: threadId, title: before.title }, messages });
        if (!sent.ok) throw new Error(`Receiver: ${sent.message}`);
        summary.dm.threads++;
        summary.dm.messages += messages.length;
      }
      state.rows[before.title] = before.preview;
      await saveState(state);
    }
  }

  async function syncStories(state, summary) {
    const tray = await Stories.fetchTray();
    if (!tray.ok) throw new Error(tray.message);
    const myUserId = ReadOnlyApi.myUserId();

    for (const reel of tray.tray) {
      const verdict = ReadPolicy.reelVerdict(reel, myUserId);
      if (!verdict.readable) {
        bump(summary.stories.skipped, verdict.reason);
        continue;
      }
      const reelId = String(reel.id);
      const latest = Number(reel.latest_reel_media);
      if (state.reels[reelId] >= latest) {
        summary.stories.unchanged++;
        continue;
      }

      const stories = [];
      for (const mediaId of reel.media_ids || []) {
        const item = await Stories.fetchStoryItem(mediaId);
        if (item && ReadPolicy.isSeenStory(item, verdict.cutoffTs)) stories.push(Stories.parseStory(mediaId, item));
        await wait(400);
      }

      if (stories.length) {
        const owner = reel.user || {};
        const sent = await deliver({
          kind: 'story',
          user: { id: reelId, username: owner.username || '', fullName: owner.full_name || '' },
          stories,
        });
        if (!sent.ok) throw new Error(`Receiver: ${sent.message}`);
        summary.stories.accounts++;
        summary.stories.items += stories.length;
      }
      state.reels[reelId] = latest;
      await saveState(state);
    }

    const inTray = new Set(tray.tray.map(r => String(r.id)));
    for (const id of Object.keys(state.reels)) if (!inTray.has(id)) delete state.reels[id];
    await saveState(state);
  }

  /**
   * @param opts.manual true when the owner pressed the button. An automatic run
   *   reads DMs only while the tab is in the background, so it never moves a
   *   screen the owner is looking at.
   */
  async function run(opts) {
    if (running) return { started: false, reason: 'already_running' };
    running = true;
    const manual = !!(opts && opts.manual);

    const summary = {
      startedAt: new Date().toISOString(),
      finishedAt: null,
      ok: false,
      error: null,
      dm: { ran: false, threads: 0, messages: 0, unchanged: 0, skipped: {} },
      stories: { accounts: 0, items: 0, unchanged: 0, skipped: {} },
    };

    try {
      if (!ReadOnlyApi.myUserId()) throw new Error('Log into Instagram first.');
      const state = await loadState();

      if (manual || document.hidden) {
        summary.dm.ran = true;
        await syncDms(state, summary);
      }
      await syncStories(state, summary);
      summary.ok = true;
    } catch (e) {
      summary.error = e.message || 'Sync failed.';
    } finally {
      // Never leave a conversation open behind us.
      if (Screen.openThreadId()) Screen.backToInbox();
      summary.finishedAt = new Date().toISOString();
      running = false;
      await browserAPI.storage.local.set({ [LAST_RUN_KEY]: summary }).catch(() => {});
      await deliver({ kind: 'summary', summary }).catch(() => {});
    }
    return summary;
  }

  /** Fire and return; the result lands in storage under igReaderLastRun. */
  function start(opts) {
    if (running) return { started: false, reason: 'already_running' };
    run(opts);
    return { started: true };
  }

  return { run, start, isRunning: () => running };
})());
