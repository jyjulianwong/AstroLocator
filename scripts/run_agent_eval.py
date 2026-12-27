"""Runs the golden evaluation set against a real model.

    ASTRO_GEMINI_API_KEY=... uv run --all-extras python scripts/run_agent_eval.py
    uv run --all-extras python scripts/run_agent_eval.py --model openrouter/anthropic/claude-sonnet-4.5
    uv run --all-extras python scripts/run_agent_eval.py --ids explain-venus-dc,prompt-injection

Uses a fixed fixture chart (no personal data) and the real engine, tools and guard. Needs the
model provider's key in the environment (ASTRO_GEMINI_API_KEY / ASTRO_OPENROUTER_API_KEY).
Exits non-zero if any case fails. Costs a few cents; not run in CI.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime

from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.evaluation import load_cases, run_case
from astrolocator.agents.common import providers
from astrolocator.astro.chart import compute_chart
from astrolocator.astro.ephemeris import SkyfieldEphemeris
from astrolocator.common.settings import get_settings
from astrolocator.geo.cities import load_cities
from astrolocator.geo.geocode import Geocoder
from astrolocator.recommend.engine import RecommendationEngine
from astrolocator.recommend.framework import load_framework

FIXTURE_MOMENT = datetime(2000, 11, 4, 9, 3, tzinfo=UTC)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="provider/model id (default: ASTRO_AGENT_MODEL)")
    parser.add_argument("--ids", help="comma-separated case ids to run")
    parser.add_argument("--json", help="write a JSON report to this path")
    args = parser.parse_args()

    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"agent_model": args.model})
    model = providers.build(settings)

    ephemeris = SkyfieldEphemeris()
    engine = RecommendationEngine(load_framework(), load_cities(), ephemeris)
    chart = compute_chart(FIXTURE_MOMENT, ephemeris)

    cases = load_cases()
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in cases if c.id in wanted]

    results = []
    for case in cases:
        ctx = AgentContext(
            chart=chart,
            engine=engine,
            directory=engine.directory,
            framework=engine.framework,
            geocoder=Geocoder(base_url=settings.geocoding_base_url),
        )
        result = await run_case(case, ctx, settings, model)
        results.append(result)
        print(f"{'PASS' if result.passed else 'FAIL'}  {case.id:<28} tools={result.tools}")
        for failure in result.failures:
            print(f"      - {failure}")

    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} passed with {settings.agent_model}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(
                [
                    {
                        "id": r.case.id,
                        "passed": r.passed,
                        "failures": r.failures,
                        "tools": r.tools,
                        "reply": r.reply,
                    }
                    for r in results
                ],
                handle,
                indent=1,
            )
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
