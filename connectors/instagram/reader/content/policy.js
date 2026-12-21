/**
 * Read policy: the agent only reads what the account owner has already read.
 *  - DM: a conversation is opened only if its inbox row looks exactly like a
 *    read row. Anything else (bold text, a dot, an unknown layout) is "unread".
 *  - Story: an account is collected only when all of its stories are seen.
 * Pure functions on plain data. Every check fails closed.
 */

/* exported ReadPolicy */
// eslint-disable-next-line no-var
var ReadPolicy = (() => {
  'use strict';

  function num(v) {
    if (v === null || v === undefined || v === '') return NaN;
    const n = Number(v);
    return Number.isFinite(n) ? n : NaN;
  }

  /**
   * @param facts measured from one inbox row by Screen.rowFacts:
   *   { title, preview, weights: number[], titleColor, previewColor, unreadDots }
   */
  function rowVerdict(facts) {
    if (!facts || typeof facts !== 'object') return { readable: false, reason: 'bad_row' };
    if (!facts.title || typeof facts.preview !== 'string') return { readable: false, reason: 'bad_row' };
    const weights = facts.weights;
    if (!Array.isArray(weights) || weights.length < 2) return { readable: false, reason: 'bad_row' };
    // Unread rows are drawn bold; read rows use the regular weight throughout.
    if (!weights.every(w => Number.isFinite(w) && w < 500)) return { readable: false, reason: 'unread' };
    // Read rows show the preview in a muted colour, different from the name.
    if (!facts.titleColor || !facts.previewColor || facts.titleColor === facts.previewColor) {
      return { readable: false, reason: 'unread' };
    }
    if (facts.unreadDots !== 0) return { readable: false, reason: 'unread' };
    return { readable: true, reason: 'ok' };
  }

  /** @param reel one entry of tray from /feed/reels_tray/ */
  function reelVerdict(reel, myUserId) {
    if (!reel || typeof reel !== 'object') return { readable: false, reason: 'bad_reel' };
    if (!/^[0-9]+$/.test(String(reel.id || ''))) return { readable: false, reason: 'not_user_reel' };
    if (reel.reel_type !== 'user_reel') return { readable: false, reason: 'not_user_reel' };
    if (String(reel.id) === String(myUserId)) return { readable: false, reason: 'own_story' };

    const seen = num(reel.seen);
    const latest = num(reel.latest_reel_media);
    if (Number.isNaN(seen) || Number.isNaN(latest) || latest <= 0) return { readable: false, reason: 'no_seen_state' };
    if (seen <= 0) return { readable: false, reason: 'unseen' };
    if (seen < latest) return { readable: false, reason: 'partly_seen' };
    return { readable: true, reason: 'ok', cutoffTs: seen };
  }

  /** A story item is kept only if it is a story taken no later than the seen mark. */
  function isSeenStory(item, cutoffTs) {
    if (!item || item.product_type !== 'story') return false;
    const ts = num(item.taken_at);
    return !Number.isNaN(ts) && ts <= cutoffTs;
  }

  return { rowVerdict, reelVerdict, isSeenStory };
})();
