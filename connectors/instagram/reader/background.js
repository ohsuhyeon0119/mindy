/**
 * Background worker: schedules runs, serves waits (timers in background tabs
 * are throttled), and forwards batches to the local receiver.
 * It never contacts Instagram and never opens a tab; its only network call is
 * the POST to 127.0.0.1 below.
 */

const browserAPI = typeof browser !== 'undefined' ? browser : chrome;

const RECEIVER_URL = 'http://127.0.0.1:47815/ingest';
const ALARM = 'ig-reader-sync';
const PERIOD_MINUTES = 30;
const MAX_WAIT_MS = 5000;

const CONTENT_SCRIPTS = [
  'content/readonly.js',
  'content/policy.js',
  'content/screen.js',
  'content/stories.js',
  'content/sync.js',
];

function ensureAlarm() {
  browserAPI.alarms.get(ALARM).then(existing => {
    if (!existing) browserAPI.alarms.create(ALARM, { periodInMinutes: PERIOD_MINUTES });
  });
}
browserAPI.runtime.onInstalled.addListener(ensureAlarm);
browserAPI.runtime.onStartup.addListener(ensureAlarm);

async function startSync(manual) {
  const tabs = await browserAPI.tabs.query({ url: 'https://www.instagram.com/*' });
  const tab = tabs.find(t => !t.discarded);
  if (!tab) return { started: false, message: '열려 있는 인스타그램 탭이 없습니다.' };

  try {
    await browserAPI.scripting.executeScript({ target: { tabId: tab.id }, files: CONTENT_SCRIPTS });
    const [res] = await browserAPI.scripting.executeScript({
      target: { tabId: tab.id },
      args: [manual],
      func: (isManual) => (typeof IgReader === 'object' ? IgReader.start({ manual: isManual }) : null),
    });
    const result = res && res.result;
    if (result && result.started) return { started: true };
    if (result && result.reason === 'already_running') return { started: false, message: '이미 동기화 중입니다.' };
    return { started: false, message: '인스타그램 탭을 새로고침한 뒤 다시 시도해 주세요.' };
  } catch (e) {
    return { started: false, message: e.message || '동기화를 시작하지 못했습니다.' };
  }
}

async function forwardBatch(batch) {
  try {
    const resp = await fetch(RECEIVER_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(batch),
    });
    if (!resp.ok) return { ok: false, message: `receiver responded ${resp.status}` };
    return { ok: true };
  } catch (_) {
    return { ok: false, message: 'local receiver is not running (npm run receiver)' };
  }
}

browserAPI.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === ALARM) startSync(false);
});

browserAPI.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === 'WAIT') {
    setTimeout(() => sendResponse(true), Math.min(Math.max(Number(msg.ms) || 0, 0), MAX_WAIT_MS));
    return true;
  }
  if (msg.type === 'BATCH') {
    forwardBatch(msg.batch).then(sendResponse);
    return true;
  }
  if (msg.type === 'SYNC_NOW') {
    startSync(true).then(sendResponse);
    return true;
  }
  return false;
});
