"""Capture spec task 2: origin through the pipeline, prompts, API shape, migration, profile zone.

Fakes only (no live Nebius). Database tests use the real test Postgres.
"""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from capture_support import bearer, issue_token, temp_business
from sqlalchemy import text

from contentbu.api.app import create_app
from contentbu.api.deps import Components
from contentbu.components import (
    Classification,
    FakeClassifier,
    FakeGenerator,
    FakeIdeaGenerator,
    FakeLLMReviewer,
    FakeNebiusClient,
    IdeaConcept,
    NebiusGenerator,
)
from contentbu.components.idea_generator import NebiusIdeaGenerator
from contentbu.components.protocols import BusinessContext
from agentbu.config import Settings
from agentbu.origin import CaptureOrigin, OverrideNotAllowedError, SourceLink
from agentbu.repository import BusinessProfileInput
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import GenerationMemory, IdeaOut
from contentbu.services import CaptureDeps, GenerationDeps, generate_content, submit_capture
from contentbu.pack import load_style_pack

NOW = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
PACK = load_style_pack("professional-services")
from agentbu.testing.fixtures import ALEMBIC_DIR, alembic_env


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k"
    )


def _capture_out(bid, **over) -> CaptureOut:
    base = dict(
        id=uuid4(), business_id=bid, source_type="mcp", content="Q2 payment is due June 15",
        classification="business_relevant", created_at=NOW, captured_at=NOW,
        source_url="https://www.irs.gov/x", source_title="IRS Form 1040-ES 2026",
        origin_app="Claude", verified=True,
    )
    base.update(over)
    return CaptureOut(**base)


# -- prompts: date, origin, trust (no database) ---------------------------------------------


async def test_idea_prompt_gets_todays_date_in_the_business_zone_and_the_origin(settings):
    bid = uuid4()
    fake = FakeNebiusClient([{"ideas": [{"title": "t", "summary": "", "source_capture_ids": []}]}])
    late = dt.datetime(2026, 11, 9, 3, 0, tzinfo=dt.UTC)  # still Nov 8 in Los Angeles
    gen = NebiusIdeaGenerator(
        fake, settings, business_id=bid, style_pack=PACK, business_name="ContaBu",
        timezone="America/Los_Angeles", clock=lambda: late,
    )
    await gen.generate(_capture_out(bid), BusinessContext())
    prompt = fake.calls[0].messages[0]["content"]
    assert "Today is Sunday, November 8, 2026" in prompt
    assert "via Claude" in prompt and "IRS Form 1040-ES 2026" in prompt and "https://www.irs.gov/x" in prompt
    assert "only a search query" not in prompt and "previous attempt" not in prompt

    utc_gen = NebiusIdeaGenerator(
        FakeNebiusClient([{"ideas": [{"title": "t", "source_capture_ids": []}]}]),
        settings, business_id=bid, style_pack=PACK, business_name="ContaBu",
        timezone="UTC", clock=lambda: late,
    )
    await utc_gen.generate(_capture_out(bid), BusinessContext())
    assert "Today is Monday, November 9, 2026" in utc_gen._client.calls[0].messages[0]["content"]


async def test_idea_prompt_for_a_query_and_for_a_retry(settings):
    bid = uuid4()
    fake = FakeNebiusClient([{"ideas": [{"title": "t", "source_capture_ids": []}]}])
    gen = NebiusIdeaGenerator(fake, settings, business_id=bid, style_pack=PACK, business_name="ContaBu")
    await gen.generate(
        _capture_out(bid, source_type="extension", origin_app="Google"),
        BusinessContext(), kind="search_query", avoid_numbers=("2025", "40"),
    )
    prompt = fake.calls[0].messages[0]["content"]
    assert "only a search query" in prompt and "State no facts" in prompt
    assert "2025, 40" in prompt


async def test_generation_prompt_gets_origin_trust_kind_and_date(settings):
    bid = uuid4()
    sourced = _capture_out(bid, source_title="SOURCED-TITLE")
    nosrc = _capture_out(bid, source_url="", source_title="", verified=False, content="NO-SOURCE-TEXT")
    query = _capture_out(
        bid, source_type="extension", origin_app="Google", verified=False, content="QUERY-TEXT"
    )
    idea = IdeaOut(
        id=uuid4(), business_id=bid, status="new", title="T", captures=[sourced],
        created_at=NOW, updated_at=NOW,
    )
    profile = BusinessProfileOut(
        id=uuid4(), business_id=bid, created_at=NOW, updated_at=NOW, name="ContaBu",
        timezone="America/New_York",
    )
    fake = FakeNebiusClient([{"post_text": "t", "claims": []}])
    gen = NebiusGenerator(fake, settings, business_id=bid, clock=lambda: NOW)
    await gen.generate(idea, [sourced, nosrc, query], profile, GenerationMemory(), PACK.network("linkedin"), PACK)
    prompt = fake.calls[0].messages[0]["content"]
    assert "Today is Sunday, November 8, 2026" in prompt
    assert f"[capture {sourced.id}] SOURCED-TITLE (https://www.irs.gov/x)" in prompt
    assert f"[capture {nosrc.id}] [no source]" in prompt
    assert f"[capture {query.id}] [search query: a topic, not a source]" in prompt


# -- database: origin through submit_capture and the API --------------------------------------


@pytest.mark.integration
async def test_mcp_capture_with_and_without_sources_is_stored_with_the_right_trust(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        deps = CaptureDeps(
            repo, FakeClassifier(default=Classification.BUSINESS_RELEVANT), FakeIdeaGenerator()
        )
        with_src = await submit_capture(
            deps, bid, "from irs.gov", False,
            CaptureOrigin(
                source_type="mcp", origin_app="Claude",
                sources=(SourceLink("https://irs.gov/a", "IRS A"), SourceLink("https://irs.gov/b")),
                captured_at=NOW - dt.timedelta(days=2),
            ),
            now=NOW,
        )
        without = await submit_capture(
            deps, bid, "from memory", False, CaptureOrigin(source_type="mcp", origin_app="Claude"), now=NOW
        )
        manual = await submit_capture(deps, bid, "my own note", now=NOW)
        a, b, c = (o.idea.captures[0] for o in (with_src, without, manual))
        assert (a.verified, b.verified, c.verified) == (True, False, True)
        assert (a.source_url, a.source_title) == ("https://irs.gov/a", "IRS A")
        assert [s.url for s in a.sources] == ["https://irs.gov/a", "https://irs.gov/b"]
        assert a.captured_at == NOW - dt.timedelta(days=2) and a.origin_app == "Claude"
        assert (c.source_type, c.source_url, c.origin_app, c.sources) == ("manual", "", "", [])
        assert c.captured_at == NOW
        trust = await repo.get_capture_trust(bid)
        assert [(t.verified, t.search_query) for t in (trust[a.id], trust[b.id], trust[c.id])] == [
            (True, False), (False, False), (True, False),
        ]
        # The service itself refuses an override off the manual channel.
        with pytest.raises(OverrideNotAllowedError):
            await submit_capture(deps, bid, "x", True, CaptureOrigin(source_type="extension"), now=NOW)


@pytest.mark.integration
async def test_generator_payload_and_post_api_carry_each_claims_origin(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        ideas = FakeIdeaGenerator()
        deps = CaptureDeps(repo, FakeClassifier(default=Classification.BUSINESS_RELEVANT), ideas)
        out = await submit_capture(
            deps, bid, "IRS says June 15", False,
            CaptureOrigin(
                source_type="mcp", origin_app="Claude",
                sources=(SourceLink("https://www.irs.gov/x", "IRS FAQ"),),
            ),
            now=NOW,
        )
        cap = out.idea.captures[0]
        generator = FakeGenerator.with_sources("Taxes are due soon.", [cap.id])
        res = await generate_content(
            GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, out.idea.id, "linkedin"
        )
        (sent,) = generator.calls[0].captures
        assert (sent.source_url, sent.source_title, sent.origin_app, sent.verified) == (
            "https://www.irs.gov/x", "IRS FAQ", "Claude", True,
        )
        (claim,) = res.post.claims
        assert claim.source.verified is True and claim.source.source_url == "https://www.irs.gov/x"
        assert claim.source.origin_app == "Claude" and claim.source.source_type == "mcp"

        app = create_app(session_factory)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            body = (await client.get(f"/api/businesses/{bid}/posts/{res.post.id}")).json()
            listed = (await client.get(f"/api/businesses/{bid}/posts")).json()
        for payload in (body, listed[0]):
            source = payload["claims"][0]["source"]
            assert source["source_url"] == "https://www.irs.gov/x"
            assert source["source_title"] == "IRS FAQ"
            assert source["verified"] is True
            assert source["sources"] == [{"url": "https://www.irs.gov/x", "title": "IRS FAQ"}]


@pytest.mark.integration
async def test_profile_timezone_round_trips_through_the_repository_and_the_api(session_factory):
    async with temp_business(session_factory, timezone="America/New_York") as (repo, _, bid):
        assert (await repo.get_profile(bid)).timezone == "America/New_York"
        app = create_app(session_factory)
        token = await issue_token(session_factory, bid, "pwa")
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
        ) as client:
            res = await client.put(
                f"/api/businesses/{bid}/profile", json={"name": "Capture Co", "timezone": "Europe/Madrid"}
            )
            assert res.status_code == 200 and res.json()["timezone"] == "Europe/Madrid"
            bad = await client.put(
                f"/api/businesses/{bid}/profile", json={"name": "Capture Co", "timezone": "Mars/Base"}
            )
            assert bad.status_code == 422
        await repo.update_profile(bid, BusinessProfileInput(name="Capture Co"))
        assert (await repo.get_profile(bid)).timezone == "America/Los_Angeles"  # the default


# -- migration 0003 over existing rows ---------------------------------------------------------


def _alembic(*args: str) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", *args],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, f"alembic {' '.join(args)}:\n{proc.stdout}\n{proc.stderr}"


@pytest.mark.integration
async def test_migration_0003_keeps_existing_rows_valid(session_factory, engine):
    bid, cid = uuid4(), uuid4()
    await engine.dispose()  # release pooled connections: alembic downgrades under them
    _alembic("downgrade", "0002")
    try:
        async with session_factory() as s:
            await s.execute(text("INSERT INTO businesses (id, style_pack) VALUES (:b, 'professional-services')"), {"b": bid})
            await s.execute(
                text(
                    "INSERT INTO business_profiles (id, business_id, name, audience, topics, "
                    "trusted_sources, voice_samples, hard_rules) VALUES (:i, :b, 'Old Co', '[]', '[]', '[]', '[]', '[]')"
                ),
                {"i": uuid4(), "b": bid},
            )
            await s.execute(
                text(
                    "INSERT INTO captures (id, business_id, source_type, content, classification, created_at) "
                    "VALUES (:c, :b, 'manual', 'old note', 'business_relevant', '2026-10-01T10:00:00+00')"
                ),
                {"c": cid, "b": bid},
            )
            await s.commit()
        await engine.dispose()
        _alembic("upgrade", "head")

        async with session_factory() as s:
            row = (
                await s.execute(
                    text(
                        "SELECT source_type, source_url, source_title, origin_app, sources, verified, "
                        "captured_at = created_at AS same FROM captures WHERE id = :c"
                    ),
                    {"c": cid},
                )
            ).one()
            assert tuple(row) == ("manual", "", "", "", [], True, True)
            tz = await s.scalar(text("SELECT timezone FROM business_profiles WHERE business_id = :b"), {"b": bid})
            assert tz == "America/Los_Angeles"
            # The new constraints are live.
            for bad_sql in (
                "UPDATE captures SET source_url = 'javascript:alert(1)' WHERE id = :c",
                "UPDATE captures SET source_type = 'sms' WHERE id = :c",
            ):
                with pytest.raises(Exception):  # noqa: B017 - IntegrityError from the driver
                    await s.execute(text(bad_sql), {"c": cid})
                await s.rollback()
            await s.execute(text("UPDATE captures SET source_type = 'mcp' WHERE id = :c"), {"c": cid})
            await s.rollback()
    finally:
        await engine.dispose()
        async with session_factory() as s:
            await s.execute(text("DELETE FROM businesses WHERE id = :b"), {"b": bid})
            await s.commit()
        await engine.dispose()
