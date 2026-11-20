"""ContentBu's minimal demo mode (lean-base task 6.2).

For a business the deployment declares as a public demo, a generation request without the judges' code shows a post generated
earlier, marked ``demo``, and spends no Nebius call; with the code it runs live. Every other business, and every other route,
behaves as before. Only the hash of the code is configured; the code below is made up for this run.
"""
from __future__ import annotations

import hashlib
import secrets

import httpx
import pytest
from api_env import Env
from capture_support import bearer
from sqlalchemy import delete

from agentbu.models import PublicRateEvent
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.api.app import create_app
from contentbu.limits import ContentBuLimits

pytestmark = pytest.mark.integration

CODE = "judges-" + secrets.token_hex(12)
CODE_HASH = hashlib.sha256(CODE.encode()).hexdigest()


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


@pytest.fixture(autouse=True)
async def clean_guesses(session_factory):
    yield
    async with session_factory() as session:
        await session.execute(delete(PublicRateEvent))
        await session.commit()


def app_for(env: Env, *, demo: bool, hashes=(CODE_HASH,)):
    limits = ContentBuLimits(
        public_demo_business_ids=(env.a,) if demo else (),
        judges_code_hashes=hashes,
        public_ip_hash_key="demo-test-key",
        judges_guesses_per_hour=3,
    )
    return create_app(env.session_factory, component_factory=env.fakes.factory, limits=limits)


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


def generate_url(env: Env, idea_id=None) -> str:
    return f"/api/businesses/{env.a}/ideas/{idea_id or env.ids['iid']}/generate"


async def new_idea(env: Env):
    """A fresh ``new`` idea: a live generation marks its idea used, so each live request needs its own."""
    async with env.session_factory() as session:
        idea = await ContentRepository(session).add_idea(env.a, IdeaInput(title="Taxes again", capture_ids=(env.ids["cid"],)))
        return idea.id


async def test_a_demo_business_without_the_code_shows_an_earlier_post_and_spends_nothing(env):
    before = env.fakes.generator.call_count
    async with client(app_for(env, demo=True)) as c:
        res = await c.post(generate_url(env), json={"network": "linkedin"}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 200
    body = res.json()
    assert body["demo"] is True
    assert body["id"] == str(env.ids["pid"])  # the post that already existed
    assert body["post_text"] == "Taxes are due."
    assert env.fakes.generator.call_count == before  # no model was asked


async def test_the_same_request_with_the_code_runs_live(env):
    before = env.fakes.generator.call_count
    idea = await new_idea(env)
    async with client(app_for(env, demo=True)) as c:
        res = await c.post(
            generate_url(env, idea), json={"network": "linkedin"}, headers={**bearer(env.tokens["pwa"]), "X-Judges-Code": CODE}
        )
    assert res.status_code == 200, res.text
    assert res.json()["demo"] is False
    assert env.fakes.generator.call_count == before + 1


async def test_a_wrong_code_stays_in_demo_and_the_guesses_are_bounded(env):
    async with client(app_for(env, demo=True)) as c:
        headers = {**bearer(env.tokens["pwa"]), "X-Judges-Code": "wrong"}
        for _ in range(3):
            res = await c.post(generate_url(env), json={"network": "linkedin"}, headers=headers)
            assert res.status_code == 200 and res.json()["demo"] is True
        blocked = await c.post(
            generate_url(env), json={"network": "linkedin"}, headers={**bearer(env.tokens["pwa"]), "X-Judges-Code": CODE}
        )
    assert blocked.status_code == 429


async def test_a_business_that_is_not_a_demo_is_live_with_or_without_a_code(env):
    before = env.fakes.generator.call_count
    idea = await new_idea(env)
    async with client(app_for(env, demo=False)) as c:
        res = await c.post(generate_url(env, idea), json={"network": "linkedin"}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 200 and res.json()["demo"] is False
    assert env.fakes.generator.call_count == before + 1


async def test_with_no_code_hashes_configured_nothing_changes_for_a_non_demo_business_that_sends_a_code(env):
    before = env.fakes.generator.call_count
    idea = await new_idea(env)
    async with client(app_for(env, demo=False, hashes=())) as c:
        res = await c.post(
            generate_url(env, idea), json={"network": "linkedin"}, headers={**bearer(env.tokens["pwa"]), "X-Judges-Code": CODE}
        )
    assert res.status_code == 200 and res.json()["demo"] is False
    assert env.fakes.generator.call_count == before + 1


async def test_the_code_is_in_no_response_and_the_token_rules_are_unchanged(env):
    async with client(app_for(env, demo=True)) as c:
        no_token = await c.post(generate_url(env), json={"network": "linkedin"}, headers={"X-Judges-Code": CODE})
        ok = await c.post(
            generate_url(env), json={"network": "linkedin"}, headers={**bearer(env.tokens["pwa"]), "X-Judges-Code": CODE}
        )
    assert no_token.status_code == 401  # the code replaces no token
    assert CODE not in no_token.text and CODE not in ok.text and CODE not in str(ok.headers)
