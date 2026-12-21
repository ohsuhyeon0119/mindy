import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import mindy.harness.console as console_module
from mindy.harness.mockweb import render
from mindy.config import load_config


@pytest.mark.asyncio
async def test_console_uses_its_own_port_for_source_and_booking_pages(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    for name in ("config", "prompts", "skills"):
        shutil.copytree(root / name, tmp_path / name)
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "scenarios" / "sample.yaml").write_text(
        'name: sample\nstart: "2026-12-10T12:00:00"\n'
        'seed:\n  world:\n    listings:\n'
        '      - {id: item, title: Exhibition, body: example, published: true}\nsteps: []\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(console_module, "ROOT", tmp_path)
    monkeypatch.setattr(console_module, "load_config", lambda data_dir=None, **kwargs: load_config(root=tmp_path, data_dir=data_dir, **kwargs))
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    console = console_module.Console(port=9456)
    try:
        await console.load("sample")
        service = console.r.S
        item = service.sources["livestage"].fetch("item", service.clock.now())
        assert item.url == "http://127.0.0.1:9456/web/livestage/item"
        service.db.run("INSERT INTO executions(session_id,step,status,detail,at) VALUES(?,?,?,?,?)",
                       ("s", "open_booking", "OK", '{"listing_id":"item"}', service.clock.now().isoformat()))
        booking_url = console.app_state()["browser"]["s"]["url"]
        assert booking_url == "http://127.0.0.1:9456/web/livestage/item/booking"
        status, body, _ = render(urlsplit(booking_url).path, service.world.load(), service.cfg.runtime.timezone, tmp_path)
        assert status == 200 and b"Exhibition" in body
    finally:
        if console.stack:
            await console.stack.aclose()
