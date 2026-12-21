/**
 * Read-only gateway — the only network access this extension has to Instagram.
 * GET only, two exact paths. Everything else throws before a request is made.
 * (DMs are not requested at all: they are read from the screen, see screen.js.)
 */

/* exported ReadOnlyApi */
// eslint-disable-next-line no-var
var ReadOnlyApi = (() => {
  'use strict';

  const ORIGIN = 'https://www.instagram.com';
  const ALLOWED_PATHS = [
    /^\/api\/v1\/feed\/reels_tray\/$/,       // story list with seen state
    /^\/api\/v1\/media\/[0-9]+\/info\/$/,    // one story item
  ];

  function isAllowed(urlString) {
    let url;
    try { url = new URL(urlString); } catch (_) { return false; }
    if (url.origin !== ORIGIN || url.username || url.password) return false;
    return ALLOWED_PATHS.some(re => re.test(url.pathname));
  }

  function cookie(name) {
    const hit = document.cookie.split('; ').find(c => c.startsWith(name + '='));
    return hit ? hit.split('=')[1] : '';
  }

  /** GET an allowlisted path and return { status, text }. No method or body parameter exists. */
  async function get(path) {
    const urlString = ORIGIN + path;
    if (!isAllowed(urlString)) {
      throw new Error(`ReadOnlyApi: blocked non-allowlisted request: ${String(path).slice(0, 80)}`);
    }
    const resp = await fetch(urlString, {
      method: 'GET',
      credentials: 'include',
      headers: {
        'X-CSRFToken': cookie('csrftoken'),
        'X-IG-App-ID': '936619743392459',
        'X-ASBD-ID': '129477',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': '*/*',
      },
    });
    return { status: resp.status, text: await resp.text() };
  }

  return { get, isAllowed, myUserId: () => cookie('ds_user_id') };
})();
