"""Publishing task 3: ``GET /api/me``, ``GET /api/demo-businesses``, the setting, and ``business_name`` in ``GET /app``."""
from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest
from api_env import Env
from capture_support import FakeComponents, bearer
from sqlalchemy import delete

from contentbu.api.app import create_app
from contentbu.config import ContentBuSettings as Settings
from contentbu.limits import ContentBuLimits
from agentbu.models import Business
from agentbu.repository import BusinessProfileInput
from contentbu.repository import ContentRepository

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


# -- GET /api/me -------------------------------------------------------------------------------------------------------


async def test_me_returns_exactly_id_name_and_industry(env):
    async with env.client() as c:
        res = await c.get("/api/me", headers=bearer(env.tokens["pwa"]))
        other = await c.get("/api/me", headers=bearer(env.b_pwa))
    assert res.status_code == 200
    assert set(res.json()) == {"id", "name", "industry"}
    assert res.json() == {"id": str(env.a), "name": f"Auth Co A {env.suffix}", "industry": "professional-services"}
    assert other.json()["id"] == str(env.b) and other.json()["name"] == f"Auth Co B {env.suffix}"


async def test_me_refuses_a_missing_malformed_unknown_or_revoked_token(env):
    unknown = "cbt_" + uuid4().hex + "_" + "0" * 64
    async with env.client() as c:
        answers = [
            await c.get("/api/me"),
            await c.get("/api/me", headers={"Authorization": "Bearer nonsense"}),
            await c.get("/api/me", headers=bearer(unknown)),
            await c.get("/api/me", headers=bearer(env.revoked)),
            await c.get("/api/me", params={"token": env.tokens["pwa"]}),  # a query string is never read
        ]
    assert [a.status_code for a in answers] == [401] * 5
    assert len({a.text for a in answers}) == 1  # always the same body


@pytest.mark.parametrize("label", ["mcp", "extension"])
async def test_me_refuses_a_token_of_another_label(env, label):
    async with env.client() as c:
        res = await c.get("/api/me", headers=bearer(env.tokens[label]))
    assert res.status_code == 403 and res.json()["code"] == "forbidden"
    assert str(env.a) not in res.text


async def test_me_is_not_a_listing(env):
    async with env.client() as c:
        res = await c.get("/api/me", headers=bearer(env.tokens["pwa"]), params={"business_id": str(env.b)})
    assert res.json()["id"] == str(env.a)  # the token decides, nothing else can


# -- business_name in GET /app -----------------------------------------------------------------------------------------


async def test_app_setup_carries_the_business_name(env):
    async with env.client() as c:
        res = await c.get(f"/api/businesses/{env.a}/app")
    assert res.json()["business_name"] == f"Auth Co A {env.suffix}"


# -- GET /api/demo-businesses ------------------------------------------------------------------------------------------


async def _demo_app(session_factory, ids):
    fakes = FakeComponents()
    app = create_app(session_factory, component_factory=fakes.factory, limits=ContentBuLimits(public_demo_business_ids=tuple(ids)))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def test_an_empty_setting_lists_nothing(session_factory, env):
    async with await _demo_app(session_factory, ()) as c:
        res = await c.get("/api/demo-businesses")
    assert res.status_code == 200 and res.json() == []


async def test_listed_ids_come_back_in_order_with_id_and_name_only(session_factory, env):
    async with await _demo_app(session_factory, (env.b, env.a)) as c:
        res = await c.get("/api/demo-businesses")
    assert res.status_code == 200  # open: no token
    assert res.json() == [
        {"id": str(env.b), "name": f"Auth Co B {env.suffix}"},
        {"id": str(env.a), "name": f"Auth Co A {env.suffix}"},
    ]
    assert all(set(item) == {"id", "name"} for item in res.json())


async def test_a_missing_id_is_skipped_and_no_parameter_widens_the_list(session_factory, env):
    async with await _demo_app(session_factory, (uuid4(), env.a)) as c:
        res = await c.get("/api/demo-businesses", params={"all": "true", "business_id": str(env.b), "limit": 100})
    assert [item["id"] for item in res.json()] == [str(env.a)]


async def test_a_business_not_listed_is_not_listed(session_factory):
    async with session_factory() as s:
        biz, _, _ = await ContentRepository(s).upsert_business_profile(
            "professional-services", BusinessProfileInput(name=f"Unlisted {uuid4().hex[:8]}")
        )
    try:
        async with await _demo_app(session_factory, ()) as c:
            assert (await c.get("/api/demo-businesses")).json() == []
    finally:
        async with session_factory() as s:
            await s.execute(delete(Business).where(Business.id == biz.id))
            await s.commit()


# -- the setting ---------------------------------------------------------------------------------------------------------


def _settings(**kw):
    return Settings(DATABASE_URL="postgresql+asyncpg://u:p@localhost/db", NEBIUS_API_KEY="k", _env_file=None, **kw)


def test_the_setting_defaults_to_empty():
    assert ContentBuLimits.from_settings(_settings()).public_demo_business_ids == ()


def test_the_setting_parses_a_list_of_ids():
    a, b = uuid4(), uuid4()
    limits = ContentBuLimits.from_settings(_settings(PUBLIC_DEMO_BUSINESS_IDS=f" {a} , {b},"))
    assert limits.public_demo_business_ids == (a, b)
    assert all(isinstance(i, UUID) for i in limits.public_demo_business_ids)


def test_an_invalid_setting_fails_without_printing_the_value():
    secret_looking = "not-a-uuid-sk-12345"
    with pytest.raises(ValueError) as info:
        _settings(PUBLIC_DEMO_BUSINESS_IDS=f"{uuid4()},{secret_looking}")
    assert "PUBLIC_DEMO_BUSINESS_IDS" in str(info.value)
    assert secret_looking not in str(info.value)
