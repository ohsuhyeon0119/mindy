"""스토리 사진 읽기. 사진 한 장을 시각 모델에 보여 주고 무엇이 찍혔는지 한두 문장으로 받는다.

사람의 얼굴이나 신원은 묻지 않는다. 필요한 것은 그 사람이 요즘 무엇에 마음을 두는지 짐작할 단서뿐이다.
"""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from mindy.config import Config
from mindy.core.db import Database

PROMPT = ("이 사진은 지인이 SNS 스토리에 올린 것이다. 사진에 무엇이 있는지(물건, 장소, 활동)를 한국어 한두 문장으로 사실대로 적어라. "
          "사진 속 글자가 있으면 옮겨 적는다. 사람이 누구인지, 어떤 감정인지는 짐작하지 않는다. 보이지 않는 것은 쓰지 않는다.")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


class StoryReader:
    def __init__(self, cfg: Config, db: Database) -> None:
        self.cfg, self.db = cfg, db

    def __call__(self, image: str | None) -> str | None:
        """사진 파일이 없거나 읽기에 실패하면 None. 그때는 호출한 쪽이 딸린 설명을 쓴다."""
        if not image:
            return None
        path = Path(image) if Path(image).is_absolute() else self.cfg.root / self.cfg.stories.assets_dir / image
        if not path.exists() or path.suffix.lower() not in MIME:
            return None
        data = path.read_bytes()
        key = f"vision:{hashlib.sha1(data).hexdigest()}"
        if (cached := self.db.kv_get(key)) is not None:
            return cached
        try:
            from langchain.chat_models import init_chat_model
            model = init_chat_model(self.cfg.models.vision)
            url = f"data:{MIME[path.suffix.lower()]};base64,{base64.b64encode(data).decode()}"
            out = model.invoke([{"role": "user", "content": [{"type": "text", "text": PROMPT},
                                                             {"type": "image_url", "image_url": {"url": url}}]}])
            text = out.content if isinstance(out.content, str) else "".join(b.get("text", "") for b in out.content if isinstance(b, dict))
        except Exception:       # noqa: BLE001  사진을 못 읽어도 수집은 멈추지 않는다
            return None
        text = " ".join(text.split())
        self.db.kv_set(key, text)
        return text
