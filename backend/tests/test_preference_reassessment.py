import json
from datetime import datetime
from zoneinfo import ZoneInfo

from mindy.agents.tools import set_preference
from mindy.config import load_config
from mindy.core.clock import VirtualClock
from mindy.services import build_services


def test_new_preference_emits_memory_update_once_and_reuses_existing_flow(tmp_path):
    cfg = load_config(data_dir=tmp_path)
    cfg.stories.vision = False
    s = build_services(cfg, VirtualClock(datetime(2026, 12, 22, 12, tzinfo=ZoneInfo('Asia/Seoul'))))
    try:
        change = set_preference(s)
        change('식사 제한', json.dumps('견과류 알레르기', ensure_ascii=False))
        rows = s.db.all("SELECT * FROM events WHERE type='UpdateMemory'")
        assert len(rows) == 1
        payload = json.loads(rows[0]['payload'])
        assert payload['person_id'] == 'p_me' and '견과류 알레르기' in payload['statement']
        assert s.prefs.get('식사 제한') == '견과류 알레르기'
        change('식사 제한', json.dumps('견과류 알레르기', ensure_ascii=False))
        assert len(s.db.all("SELECT * FROM events WHERE type='UpdateMemory'")) == 1
        change('식사 제한', json.dumps('유제품 제외', ensure_ascii=False))
        assert len(s.db.all("SELECT * FROM events WHERE type='UpdateMemory'")) == 2
    finally:
        s.db.close()
