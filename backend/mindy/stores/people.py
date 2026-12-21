"""사람 명부와 사용자 선호. 온보딩·설정 화면과 Chat Supervisor 가 쓴다."""
from __future__ import annotations

import json
from typing import Any

from mindy.core.clock import Clock, iso
from mindy.core.db import Database, dumps


class PeopleStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert(self, person_id: str, **fields: Any) -> dict:
        cur = self.get(person_id) or {"person_id": person_id, "display_name": person_id, "aliases": [],
                                      "relation": None, "cadence_days": None, "birthday": None, "note": None}
        cur.update({k: v for k, v in fields.items() if v is not None})
        self.db.run(
            "INSERT INTO people(person_id,display_name,aliases,relation,cadence_days,birthday,note) VALUES(?,?,?,?,?,?,?)"
            " ON CONFLICT(person_id) DO UPDATE SET display_name=excluded.display_name, aliases=excluded.aliases,"
            " relation=excluded.relation, cadence_days=excluded.cadence_days, birthday=excluded.birthday, note=excluded.note",
            (person_id, cur["display_name"], dumps(cur["aliases"]), cur["relation"], cur["cadence_days"], cur["birthday"], cur["note"]))
        return cur

    def get(self, person_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM people WHERE person_id=?", (person_id,))
        return _row(row) if row else None

    def list(self) -> list[dict]:
        return [_row(r) for r in self.db.all("SELECT * FROM people ORDER BY person_id")]


def _row(r: dict) -> dict:
    r["aliases"] = json.loads(r["aliases"])
    return r


class PreferenceStore:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db, self.clock = db, clock

    def all(self) -> dict[str, Any]:
        return {r["key"]: json.loads(r["value"]) for r in self.db.all("SELECT key,value FROM preferences ORDER BY key")}

    def get(self, key: str, default: Any = None) -> Any:
        return self.all().get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.db.run("INSERT INTO preferences(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET"
                    " value=excluded.value, updated_at=excluded.updated_at", (key, dumps(value), iso(self.clock.now())))
