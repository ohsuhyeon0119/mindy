/**
 * Stories, read through two GET endpoints (no story viewer is opened, so no
 * view is recorded): the tray lists accounts with their seen state, and each
 * story item of a fully seen account is fetched one by one.
 */

/* exported Stories */
// eslint-disable-next-line no-var
var Stories = (() => {
  'use strict';

  /**
   * Story ids exceed JavaScript's exact integer range, so quote them before
   * parsing or they come back rounded and unusable.
   */
  function parseTray(text) {
    const safe = text.replace(/"media_ids":\s*\[([0-9,\s]*)\]/g, (_, ids) =>
      '"media_ids":[' + ids.split(',').map(s => s.trim()).filter(Boolean).map(s => `"${s}"`).join(',') + ']');
    const data = JSON.parse(safe);
    return Array.isArray(data.tray) ? data.tray : [];
  }

  async function fetchTray() {
    const resp = await ReadOnlyApi.get('/api/v1/feed/reels_tray/');
    if (resp.status !== 200) return { ok: false, message: `Story list failed (${resp.status}).` };
    try {
      return { ok: true, tray: parseTray(resp.text) };
    } catch (_) {
      return { ok: false, message: 'Story list had an unexpected format.' };
    }
  }

  /** @returns the raw story item, or null if it is gone or unreadable */
  async function fetchStoryItem(mediaId) {
    if (!/^[0-9]+$/.test(String(mediaId))) return null;
    const resp = await ReadOnlyApi.get(`/api/v1/media/${mediaId}/info/`);
    if (resp.status !== 200) return null;
    try {
      const data = JSON.parse(resp.text);
      return (data.items && data.items[0]) || null;
    } catch (_) {
      return null;
    }
  }

  function parseStory(mediaId, item) {
    const isVideo = item.media_type === 2;
    const image = ((item.image_versions2 || {}).candidates || [])[0];
    const video = (item.video_versions || [])[0];
    return {
      id: String(mediaId),
      takenAt: Number(item.taken_at) || 0,
      expiringAt: Number(item.expiring_at) || 0,
      mediaType: isVideo ? 'video' : 'photo',
      imageUrl: image ? image.url : '',
      videoUrl: isVideo && video ? video.url : '',
      caption: (item.caption && item.caption.text) || '',
      altText: item.accessibility_caption || '',
    };
  }

  return { parseTray, fetchTray, fetchStoryItem, parseStory };
})();
