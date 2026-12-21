"""시나리오 실행: python -m mindy.harness.run scenarios/date_course.yaml [...]"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mindy.harness.scenario import ScenarioRunner


async def main(paths: list[str]) -> int:
    reports = []
    for p in paths:
        reports.append(await ScenarioRunner(Path(p)).run())
        print()
    print("=" * 60)
    for r in reports:
        passed = sum(c.ok for c in r.checks)
        print(f"{'PASS' if r.passed else 'FAIL'}  {r.name}  기대 {passed}/{len(r.checks)}  오류 {len(r.errors)}  {r.wall_seconds}s")
    return 0 if all(r.passed for r in reports) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
