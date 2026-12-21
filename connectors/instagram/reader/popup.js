(() => {
  'use strict';
  const browserAPI = typeof browser !== 'undefined' ? browser : chrome;
  const button = document.getElementById('sync');
  const status = document.getElementById('status');

  const total = obj => Object.values(obj || {}).reduce((a, b) => a + b, 0);

  function render(last) {
    if (!last) return;
    const when = new Date(last.finishedAt || last.startedAt).toLocaleString();
    if (!last.ok) {
      status.textContent = `${when} 실패\n${last.error || '알 수 없는 오류'}`;
      return;
    }
    const dm = last.dm.ran
      ? `DM ${last.dm.messages}건 (대화 ${last.dm.threads}개), 건너뜀 ${total(last.dm.skipped)}개`
      : 'DM은 탭이 화면에 보이는 동안 자동 실행하지 않음';
    status.textContent = `${when} 완료\n${dm}\n스토리 ${last.stories.items}건 (계정 ${last.stories.accounts}개), 건너뜀 ${total(last.stories.skipped)}개`;
  }

  browserAPI.storage.local.get('igReaderLastRun').then(got => render(got.igReaderLastRun));
  browserAPI.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.igReaderLastRun) {
      button.disabled = false;
      render(changes.igReaderLastRun.newValue);
    }
  });

  button.addEventListener('click', async () => {
    button.disabled = true;
    status.textContent = '동기화 중';
    const resp = await browserAPI.runtime.sendMessage({ type: 'SYNC_NOW' }).catch(() => null);
    if (!resp || !resp.started) {
      button.disabled = false;
      status.textContent = (resp && resp.message) || '동기화를 시작하지 못했습니다.';
    }
  });
})();
