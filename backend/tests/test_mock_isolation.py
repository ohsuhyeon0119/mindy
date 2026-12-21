"""Mock replays never initialize configured real sources, even with an opted-in shell."""
from contextlib import asynccontextmanager
from pathlib import Path
import shutil

import pytest

from mindy.config import load_config
import mindy.harness.console as console_module
import mindy.harness.scenario as scenario_module


@pytest.fixture
def configured_root(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    for name in ('config', 'prompts', 'skills'):
        shutil.copytree(root / name, tmp_path / name)
    (tmp_path / 'scenarios').mkdir()
    (tmp_path / 'scenarios' / 'sample.yaml').write_text(
        'name: sample\nstart: "2026-12-10T12:00:00"\nsteps: []\n', encoding='utf-8'
    )
    # This directory does not exist. Instantiating the real source would fail.
    (tmp_path / 'config/adapters.local.toml').write_text(
        '[adapters]\nmessage_sources = ["queue", "stories", "kakao"]\n'
        '[external_inputs.kakao]\ndirectory = "/path/not/available/in/mock"\n'
        '[external_inputs.kakao.rooms]\nfriend = "friend"\n', encoding='utf-8'
    )
    monkeypatch.setenv('MINDY_USE_LOCAL_ADAPTERS', '1')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only')
    return tmp_path


def test_explicit_mock_config_ignores_real_adapters(configured_root):
    normal = load_config(root=configured_root)
    mock = load_config(root=configured_root, allow_local_adapters=False)
    assert 'kakao' in normal.adapters.message_sources
    assert mock.adapters.message_sources == ['queue', 'stories']
    assert not mock.external_inputs.kakao.rooms


@pytest.mark.asyncio
async def test_console_stays_mock_even_in_opted_in_environment(configured_root, monkeypatch):
    monkeypatch.setattr(console_module, 'ROOT', configured_root)
    monkeypatch.setattr(console_module, 'load_config',
                        lambda data_dir=None, **kw: load_config(root=configured_root, data_dir=data_dir, **kw))
    console = console_module.Console(port=9456)
    try:
        await console.load('sample')
        assert set(console.r.S.collector.sources) == {'queue', 'stories'}
        assert 'preference' not in console_module.ACTIONS
    finally:
        if console.stack:
            await console.stack.aclose()


@pytest.mark.asyncio
async def test_scenario_forces_mock_before_building_runtime(configured_root, monkeypatch):
    monkeypatch.setattr(scenario_module, 'load_config',
                        lambda data_dir=None, **kw: load_config(root=configured_root, data_dir=data_dir, **kw))
    seen = []

    class StopBeforeModels(Exception):
        pass

    @asynccontextmanager
    async def intercept(cfg, clock):
        seen.append(cfg)
        raise StopBeforeModels
        yield

    monkeypatch.setattr(scenario_module, 'open_mindy', intercept)
    runner = scenario_module.ScenarioRunner(configured_root / 'scenarios/sample.yaml', verbose=False)
    with pytest.raises(StopBeforeModels):
        await runner.run()
    assert len(seen) == 1
    assert seen[0].adapters.message_sources == ['queue', 'stories']
    assert not seen[0].external_inputs.kakao.rooms


@pytest.mark.asyncio
async def test_scenario_rejects_real_overrides_without_erasing_existing_results(configured_root, monkeypatch):
    path = configured_root / 'scenarios/sample.yaml'
    path.write_text('name: sample\nstart: "2026-12-10T12:00:00"\n'
                    'config:\n  adapters.message_sources: [kakao]\nsteps: []\n', encoding='utf-8')
    saved = configured_root / 'data/runs/sample/keep.txt'
    saved.parent.mkdir(parents=True)
    saved.write_text('previous run', encoding='utf-8')
    monkeypatch.setattr(scenario_module, 'load_config',
                        lambda data_dir=None, **kw: load_config(root=configured_root, data_dir=data_dir, **kw))
    with pytest.raises(ValueError, match='Mock replays'):
        await scenario_module.ScenarioRunner(path, verbose=False).run()
    assert saved.read_text(encoding='utf-8') == 'previous run'


@pytest.mark.asyncio
async def test_console_rejects_real_overrides_without_erasing_existing_results(configured_root, monkeypatch):
    path = configured_root / 'scenarios/sample.yaml'
    path.write_text('name: sample\nstart: "2026-12-10T12:00:00"\n'
                    'config:\n  adapters.message_sources: [kakao]\nsteps: []\n', encoding='utf-8')
    saved = configured_root / 'data/runs/console/keep.txt'
    saved.parent.mkdir(parents=True)
    saved.write_text('previous run', encoding='utf-8')
    monkeypatch.setattr(console_module, 'ROOT', configured_root)
    monkeypatch.setattr(console_module, 'load_config',
                        lambda data_dir=None, **kw: load_config(root=configured_root, data_dir=data_dir, **kw))
    with pytest.raises(ValueError, match='Mock replays'):
        await console_module.Console().load('sample')
    assert saved.read_text(encoding='utf-8') == 'previous run'
