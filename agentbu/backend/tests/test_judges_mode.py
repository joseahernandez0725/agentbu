"""The judges' code: demo mode without it, live mode with it, bounded guesses, its own budget, and only its hash is ever read."""
from __future__ import annotations

import hashlib
import logging
import secrets
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import delete

from agentbu.api.app import create_app
from agentbu.components.fakes import FakeAppCheckGate
from agentbu.components.nebius import CALL_GROUP, NebiusClient, NebiusDailyLimitError
from agentbu.limits import AppLimits
from agentbu.models import PublicRateEvent
from agentbu.plugin import AppContext
from agentbu.testing.nebius_support import MODEL, FakeOpenAI, FakeSink, Verdict, completion, make_settings
from agentbu.tools.public import ModeDep, code_matches, public_router

pytestmark = pytest.mark.integration

BUSINESS = uuid4()
APP_CHECK = {"X-Firebase-AppCheck": "valid-app-check-token"}
CODE = "judges-" + secrets.token_hex(12)  # a throwaway code made for this run: it exists nowhere else
CODE_HASH = hashlib.sha256(CODE.encode()).hexdigest()


class ModeOut(BaseModel):
    mode: str
    group: str | None


class ModePlugin:
    name = "mode-test"

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        router = public_router()

        @router.get("/mode", response_model=ModeOut)
        async def mode(business_id: UUID, mode: ModeDep) -> ModeOut:
            return ModeOut(mode=mode, group=CALL_GROUP.get())

        app.include_router(router)

    def lifespan(self, app: FastAPI):
        @asynccontextmanager
        async def run():
            yield

        return run()


def make_app(session_factory, **limits) -> FastAPI:
    defaults = dict(
        public_business_ids=(BUSINESS,),
        public_ip_hash_key=secrets.token_hex(8),
        judges_code_hashes=(CODE_HASH,),
        judges_guesses_per_hour=3,
    )
    app = create_app(session_factory, plugins=[ModePlugin()], limits=AppLimits(**{**defaults, **limits}))
    app.state.app_check_gate = FakeAppCheckGate()
    return app


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


URL = f"/api/public/businesses/{BUSINESS}/mode"


@pytest.fixture(autouse=True)
async def clean_limits(session_factory):
    yield
    async with session_factory() as session:
        await session.execute(delete(PublicRateEvent))
        await session.commit()


def test_a_code_matches_only_through_its_hash():
    assert code_matches(CODE, (CODE_HASH,))
    assert code_matches(CODE, (CODE_HASH.upper(),))
    assert code_matches(CODE, ("0" * 64, CODE_HASH))
    assert not code_matches(CODE + "x", (CODE_HASH,))
    assert not code_matches(CODE_HASH, (CODE_HASH,))  # the hash is not the code
    assert not code_matches(None, (CODE_HASH,)) and not code_matches("", (CODE_HASH,))
    assert not code_matches(CODE, ())


async def test_without_a_code_the_mode_is_demo_and_nothing_is_counted(session_factory):
    async with client(make_app(session_factory)) as c:
        response = await c.get(URL, headers=APP_CHECK)
    assert response.json() == {"mode": "demo", "group": "public"}
    async with session_factory() as session:
        scopes = {row.scope for row in (await session.execute(PublicRateEvent.__table__.select())).all()}
    assert "code_guess" not in scopes


async def test_with_the_code_the_mode_is_live_under_the_judges_budget_and_resets_after(session_factory):
    async with client(make_app(session_factory)) as c:
        response = await c.get(URL, headers={**APP_CHECK, "X-Judges-Code": CODE})
        again = await c.get(URL, headers=APP_CHECK)
    assert response.json() == {"mode": "live", "group": "judges"}
    assert again.json() == {"mode": "demo", "group": "public"}  # the next request starts from demo
    assert CALL_GROUP.get() is None


async def test_a_wrong_code_is_demo_and_the_guesses_are_bounded_even_for_the_right_code(session_factory):
    async with client(make_app(session_factory)) as c:
        headers = {**APP_CHECK, "X-Forwarded-For": "198.51.100.7"}
        for _ in range(3):  # judges_guesses_per_hour = 3
            wrong = await c.get(URL, headers={**headers, "X-Judges-Code": "wrong-code"})
            assert wrong.status_code == 200 and wrong.json()["mode"] == "demo"
        blocked = await c.get(URL, headers={**headers, "X-Judges-Code": CODE})
        assert blocked.status_code == 429 and "retry-after" in blocked.headers
        other_address = await c.get(URL, headers={**APP_CHECK, "X-Forwarded-For": "198.51.100.8", "X-Judges-Code": CODE})
        assert other_address.json()["mode"] == "live"


async def test_with_no_code_hashes_configured_a_code_is_ignored(session_factory):
    async with client(make_app(session_factory, judges_code_hashes=())) as c:
        response = await c.get(URL, headers={**APP_CHECK, "X-Judges-Code": CODE})
    assert response.json()["mode"] == "demo"


async def test_the_code_reaches_no_log_and_no_response(session_factory, caplog):
    caplog.set_level(logging.DEBUG)
    async with client(make_app(session_factory)) as c:
        ok = await c.get(URL, headers={**APP_CHECK, "X-Judges-Code": CODE})
        bad = await c.get(URL, headers={**APP_CHECK, "X-Judges-Code": CODE + "-typo"})
    for response in (ok, bad):
        assert CODE not in response.text and CODE not in str(response.headers)
    logged = "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''}" for r in caplog.records)
    assert CODE not in logged and CODE_HASH not in logged


def test_only_hashes_are_read_from_the_settings_and_they_are_never_printed():
    settings = make_settings(JUDGES_CODE_HASHES=f"{CODE_HASH.upper()}, {'f' * 64}", PUBLIC_IP_HASH_KEY="key-value")
    limits = AppLimits.from_settings(settings)
    assert limits.judges_code_hashes == (CODE_HASH, "f" * 64)
    assert CODE not in repr(settings) and CODE not in repr(limits) and CODE_HASH not in repr(limits)
    assert "key-value" not in repr(settings) and "key-value" not in repr(limits)


class GroupSink(FakeSink):
    def __init__(self, total: Decimal, by_prefix: dict[str, Decimal]):
        super().__init__()
        self.total, self.by_prefix = total, by_prefix

    async def nebius_cost_since(self, since, purpose_prefix=None):
        return self.by_prefix.get(purpose_prefix, Decimal(0)) if purpose_prefix else self.total


async def test_live_work_with_a_code_has_its_own_daily_cap_on_top_of_the_global_one():
    settings = make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal("1"), NEBIUS_JUDGES_DAILY_COST_CAP_USD=Decimal("0.5"))
    fake = FakeOpenAI(completion('{"classification": "ok"}'), completion('{"classification": "ok"}'))
    under = NebiusClient(settings, client=fake, log_sink=GroupSink(Decimal("0.6"), {"judges_": Decimal("0.4")}))
    over = NebiusClient(settings, client=fake, log_sink=GroupSink(Decimal("0.6"), {"judges_": Decimal("0.5")}))
    token = CALL_GROUP.set("judges")
    try:
        call = dict(messages=[{"role": "user", "content": "x"}], response_schema=Verdict, model_id=MODEL, purpose="generation", business_id=uuid4())
        assert (await under.complete(**call)).parsed.classification == "ok"
        with pytest.raises(NebiusDailyLimitError):
            await over.complete(**call)
    finally:
        CALL_GROUP.reset(token)
    assert len(fake.calls) == 1
