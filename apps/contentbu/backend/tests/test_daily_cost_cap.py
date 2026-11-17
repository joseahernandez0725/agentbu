"""The daily Nebius cost cap through the real repository and the real routes (deployment spec, owner decision 7)."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import httpx
from capture_support import FakeComponents, bearer, issue_token, temp_business
from sqlalchemy import update

from agentbu.components.nebius import NebiusClient
from agentbu.models import NebiusCallLog
from agentbu.repository import NebiusLogInput
from agentbu.testing.nebius_support import FakeOpenAI, completion, make_settings
from contentbu.api.app import create_app
from contentbu.api.deps import Components
from contentbu.components import NebiusClassifier
from contentbu.limits import ContentBuLimits


def _midnight() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)


async def _log(repo, bid, cost: str) -> None:
    await repo.log_nebius_call(bid, NebiusLogInput("fake/model", 10, 10, Decimal(cost), 5, "generation"))


async def test_the_repository_sums_today_for_every_business_and_ignores_yesterday(session_factory):
    async with temp_business(session_factory, "Cap Co A") as (repo, session, a):
        async with temp_business(session_factory, "Cap Co B") as (repo_b, _s, b):
            before = await repo.nebius_cost_since(_midnight())
            await _log(repo, a, "0.25")
            await _log(repo_b, b, "0.50")
            await _log(repo, a, "9.00")  # made to look like yesterday below
            await session.execute(
                update(NebiusCallLog)
                .where(NebiusCallLog.business_id == a, NebiusCallLog.estimated_cost == Decimal("9.00"))
                .values(created_at=_midnight() - dt.timedelta(minutes=1))
            )
            await session.commit()
            assert await repo.nebius_cost_since(_midnight()) - before == Decimal("0.75")


async def test_route_at_the_cap_the_capture_answers_a_plain_error_and_nebius_is_not_called(session_factory):
    openai_fake = FakeOpenAI(completion('{"classification": "business_relevant"}'))

    async def factory(repo, business_id, style_pack):
        settings = make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal(0))  # already reached
        client = NebiusClient(settings, client=openai_fake, log_sink=repo)
        fakes = FakeComponents()
        return Components(
            classifier=NebiusClassifier(client, settings, business_id=business_id, style_pack=style_pack),
            idea_generator=fakes.ideas, generator=fakes.generator, llm_reviewer=fakes.reviewer, photo_describer=fakes.describer,
        )

    app = create_app(session_factory, component_factory=factory, limits=ContentBuLimits())
    async with temp_business(session_factory, "Cap Co C") as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            res = await client.post(
                f"/api/businesses/{bid}/captures", headers=bearer(token), json={"content": "Quarterly taxes are due soon"}
            )
        body = res.json()
        assert res.status_code == 503 and body["code"] == "daily_limit_reached"
        assert "daily limit" in body["detail"].lower()
        assert "Quarterly" not in res.text  # the owner's content is not echoed
        assert openai_fake.calls == []  # Nebius was never called
        assert await repo.list_captures(bid) == []  # and nothing was stored


async def test_route_under_the_cap_the_same_request_goes_through(session_factory):
    openai_fake = FakeOpenAI(completion('{"classification": "business_relevant"}'))

    async def factory(repo, business_id, style_pack):
        settings = make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal("100000"))
        client = NebiusClient(settings, client=openai_fake, log_sink=repo)
        fakes = FakeComponents()
        return Components(
            classifier=NebiusClassifier(client, settings, business_id=business_id, style_pack=style_pack),
            idea_generator=fakes.ideas, generator=fakes.generator, llm_reviewer=fakes.reviewer, photo_describer=fakes.describer,
        )

    app = create_app(session_factory, component_factory=factory, limits=ContentBuLimits())
    async with temp_business(session_factory, "Cap Co D") as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            res = await client.post(
                f"/api/businesses/{bid}/captures", headers=bearer(token), json={"content": "Quarterly taxes are due soon"}
            )
        assert res.status_code in (200, 201) and len(openai_fake.calls) == 1
