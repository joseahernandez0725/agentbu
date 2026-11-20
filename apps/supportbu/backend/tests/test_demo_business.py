"""The demo business (task 3.6): its profile file has fictional public facts, with no price in them, and the seed loads them.

The industry folder is found by looking for the business folder, so this test names no industry.
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import delete

from agentbu.models import Business
from agentbu.repository import MemoryRepository
from agentbu.seed import load_business
from agentbu.tools.facts import public_context
from agentbu.tools.prices import find_prices
from app_support import REPO

INDUSTRIES = REPO / "agentbu" / "industries"
DEMO = "demo-home-repairs"


def _demo_profile_path():
    [path] = list(INDUSTRIES.glob(f"*/businesses/{DEMO}/profile.json"))
    return path


def test_the_demo_profile_has_public_facts_and_none_of_them_is_a_price():
    info = json.loads(_demo_profile_path().read_text(encoding="utf-8"))["profile"]["public_info"]
    assert info["services"] and info["hours"] and info["areas"]
    for key in ("services", "hours", "areas"):
        assert len(info[key]) <= 20
        for line in info[key]:
            assert len(line) <= 200 and not find_prices(line), line


@pytest.mark.integration
async def test_the_seed_loads_them_and_public_context_shows_them(session_factory):
    path = _demo_profile_path()
    industry = path.parents[2].name
    async with session_factory() as session:
        result = await load_business(session, industry, DEMO, INDUSTRIES)
        try:
            profile = await MemoryRepository(session).get_profile(result.business_id)
            for language in ("en", "es"):
                context = public_context(profile, language)
                assert "Sunnyvale" in context and "Gutter cleaning" in context
                assert "(555) 555-0199" in context
        finally:
            await session.execute(delete(Business).where(Business.id == result.business_id))
            await session.commit()
