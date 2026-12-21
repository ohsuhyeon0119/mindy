"""시연용 iOS Simulator 시스템 알림. 실제 기기용 APNs 전송기는 아니다."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from mindy.adapters.simple import LogNotifier


class SimulatorNotifier(LogNotifier):
    def __init__(self, path: Path, *, generic: bool, device: str = "booted") -> None:
        super().__init__(path)
        self.generic = generic
        self.device = device

    def send(self, notification: dict[str, Any]) -> None:
        alert = {"title": notification["lockscreen"]}
        if not self.generic and notification.get("body"):
            alert["body"] = notification["body"]
        payload = {
            "aps": {"alert": alert, "sound": "default"},
            "proposal_id": notification["proposal_id"],
        }
        # 표준 입력을 사용해 임시 파일이나 셸 명령에 대화 내용을 남기지 않는다.
        subprocess.run(
            ["xcrun", "simctl", "push", self.device, "com.example.mindy", "-"],
            input=json.dumps(payload, ensure_ascii=False), text=True,
            capture_output=True, check=True, timeout=10,
        )
        super().send(notification)
