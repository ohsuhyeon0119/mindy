/**
 * Screen reading for DMs. Instagram web no longer serves DMs over a readable
 * API, so conversations are read from what the page itself has rendered.
 *
 * This file holds the ONLY two clicks the extension can make:
 *   1. openReadRow  — open a conversation whose row passes ReadPolicy.rowVerdict
 *   2. backToInbox  — the sidebar link back to the conversation list
 * It never types, focuses the message box, or presses any other control.
 * tests/reader.test.mjs fails if a click or input appears anywhere else.
 */

/* exported Screen */
// eslint-disable-next-line no-var
var Screen = (() => {
  'use strict';

  const INBOX_LINK = 'a[href="/direct/inbox/"]';

  function textLeaves(el) {
    return Array.from(el.querySelectorAll('span,div')).filter(e => {
      if (e.children.length) return false;
      const t = e.textContent.trim();
      return t && t !== '·';
    });
  }

  function isThreadRow(el) {
    const r = el.getBoundingClientRect();
    return r.height >= 56 && r.height <= 96 && r.width >= 240 && !!el.querySelector('img') && textLeaves(el).length >= 2;
  }

  /** Conversation rows currently rendered in the inbox list, top to bottom. */
  function listRows() {
    return Array.from(document.querySelectorAll('[role="button"]')).filter(isThreadRow);
  }

  /** Plain facts about a row, for ReadPolicy.rowVerdict. */
  function rowFacts(row) {
    const leaves = textLeaves(row);
    const rowRect = row.getBoundingClientRect();
    const style = e => getComputedStyle(e);
    // A small filled dot on the right half of the row is the unread marker.
    // (The online-status dot sits on the avatar, in the left half.)
    const unreadDots = Array.from(row.querySelectorAll('div,span')).filter(e => {
      const r = e.getBoundingClientRect();
      if (!(r.width > 0 && r.width <= 14 && r.height > 0 && r.height <= 14)) return false;
      if (style(e).backgroundColor === 'rgba(0, 0, 0, 0)') return false;
      return r.left - rowRect.left > rowRect.width / 2;
    }).length;

    return {
      title: leaves[0] ? leaves[0].textContent.trim() : '',
      preview: leaves[1] ? leaves[1].textContent.trim() : '',
      weights: leaves.map(e => Number(style(e).fontWeight)),
      titleColor: leaves[0] ? style(leaves[0]).color : '',
      previewColor: leaves[1] ? style(leaves[1]).color : '',
      unreadDots,
    };
  }

  function findRow(title) {
    return listRows().find(r => rowFacts(r).title === title) || null;
  }

  function onInbox() {
    return location.pathname === '/direct/inbox/';
  }

  function openThreadId() {
    const m = location.pathname.match(/^\/direct\/t\/([0-9]+)\/?$/);
    return m ? m[1] : null;
  }

  /** Click 1 of 2. Refuses unless the row is read at the moment of the click. */
  function openReadRow(row) {
    const verdict = ReadPolicy.rowVerdict(rowFacts(row));
    if (!verdict.readable) return false;
    row.click();
    return true;
  }

  /** Click 2 of 2. */
  function backToInbox() {
    const link = document.querySelector(INBOX_LINK);
    if (!link) return false;
    link.click();
    return true;
  }

  function messageArticles() {
    return Array.from(document.querySelectorAll('[role="article"]'));
  }

  function commonAncestor(a, b) {
    const seen = new Set();
    for (let x = a; x; x = x.parentElement) seen.add(x);
    for (let y = b; y; y = y.parentElement) if (seen.has(y)) return y;
    return null;
  }

  function scrollParent(el) {
    for (let x = el; x && x !== document.body; x = x.parentElement) {
      const oy = getComputedStyle(x).overflowY;
      if ((oy === 'auto' || oy === 'scroll') && x.scrollHeight > x.clientHeight + 20) return x;
    }
    return null;
  }

  /** Ask the page to load older messages by scrolling the conversation to its top. */
  function scrollToOlder() {
    const arts = messageArticles();
    if (!arts.length) return false;
    const scroller = scrollParent(arts[0]);
    if (!scroller) return false;
    scroller.scrollTop = 0;
    return true;
  }

  /** Scroll the conversation list down to load more rows. */
  function scrollInboxList() {
    const rows = listRows();
    if (!rows.length) return false;
    const scroller = scrollParent(rows[0]);
    if (!scroller) return false;
    const before = scroller.scrollTop;
    scroller.scrollTop = scroller.scrollHeight;
    return scroller.scrollTop > before;
  }

  /** Read the messages currently rendered in the open conversation, oldest first. */
  function readOpenThread() {
    const arts = messageArticles();
    if (!arts.length) return [];
    const root = arts.length > 1 ? commonAncestor(arts[0], arts[arts.length - 1]) : arts[0].parentElement;
    const rootRect = root.getBoundingClientRect();
    const middle = rootRect.left + rootRect.width / 2;

    let timeLabel = '';
    const lastBlock = { el: null };
    const out = [];
    for (const art of arts) {
      // The message block is the child of root that contains this article.
      let block = art;
      while (block.parentElement && block.parentElement !== root) block = block.parentElement;

      if (block !== lastBlock.el) {
        lastBlock.el = block;
        const stamp = Array.from(block.querySelectorAll('span[dir] > span'))
          .find(s => !s.closest('[role="group"]') && s.textContent.trim());
        if (stamp) timeLabel = stamp.textContent.trim();
      }

      const r = art.getBoundingClientRect();
      const mine = r.left + r.width / 2 > middle;
      let senderName = '';
      const action = block.querySelector('[role="group"][aria-label] [role="button"][aria-label]');
      if (action) {
        const m = /^[A-Za-z0-9._]+/.exec(action.getAttribute('aria-label') || '');
        if (m) senderName = m[0];
      }

      const text = (art.innerText || '').trim();
      const hasVideo = !!art.querySelector('video');
      const hasImage = !!art.querySelector('img');
      const links = Array.from(art.querySelectorAll('a[href]'))
        .map(a => a.href)
        .filter(h => /^https:\/\//.test(h));

      out.push({
        sender: mine ? 'me' : (senderName || 'other'),
        kind: hasVideo ? 'video' : (hasImage && !text ? 'photo' : (text ? 'text' : 'other')),
        text,
        links: Array.from(new Set(links)),
        timeLabel,
      });
    }
    return out;
  }

  return {
    listRows, rowFacts, findRow, onInbox, openThreadId,
    openReadRow, backToInbox,
    messageArticles, scrollToOlder, scrollInboxList, readOpenThread,
  };
})();
