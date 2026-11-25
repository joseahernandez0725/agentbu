"""The tokenless owner view of the demo business: invented examples only, read-only, no database rows, no model call."""
from __future__ import annotations

import inspect
import re
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from agentbu.components.fakes import FakeNebiusClient
from agentbu.models import NebiusCallLog
from agentbu.tools.handoff import HandoffRepository
from app_support import GOOD, business, http, make_app, model_turn, owner_url
from supportbu import demo_requests as demo_requests_module
from supportbu.api import owner_demo
from supportbu.demo_requests import EXAMPLE_IDS, EXAMPLES, demo_requests

pytestmark = pytest.mark.integration

MARKER_NAME, MARKER_PHONE, MARKER_EMAIL = "Zelda Realvisitor", "(650) 123-9876", "real.stranger.zqx@gmail.com"


def demo_url(business_id) -> str:
    return f"/api/supportbu/businesses/{business_id}/demo-requests"


async def _real_row(session_factory, business_id) -> None:
    async with session_factory() as session:
        await HandoffRepository(session).create(
            business_id, app="supportbu", kind="quote_request", summary=f"Roof, Oakland, soon ({MARKER_NAME})",
            details={"job": "Roof", "area": "Oakland", "when": "soon", "name": MARKER_NAME, "phone": MARKER_PHONE,
                     "email": MARKER_EMAIL, "language": "en", "demo": True, "incomplete": False},
        )


def _no_database_rows(monkeypatch) -> None:
    def boom(*_a, **_k):
        raise AssertionError("the demo view touched the hand-off store")

    for name in ("list", "get", "create", "set_status", "delete"):
        monkeypatch.setattr(HandoffRepository, name, boom)


async def test_it_never_returns_database_rows_and_never_calls_the_model(session_factory, monkeypatch):
    client = FakeNebiusClient(default=model_turn())
    called: list[str] = []

    async def components(*_a, **_k):
        called.append("components")
        raise AssertionError("the demo view asked for a model client")

    async with business(session_factory) as bid:
        await _real_row(session_factory, bid)  # a stranger's request is in the database
        async with session_factory() as session:
            calls_before = await session.scalar(select(func.count()).select_from(NebiusCallLog))
        _no_database_rows(monkeypatch)  # any read or write of the hand-off store now fails the test
        async with http(make_app(session_factory, [bid], client=client, components=components)) as c:
            r = await c.get(demo_url(bid))
        async with session_factory() as session:
            calls_after = await session.scalar(select(func.count()).select_from(NebiusCallLog))
    assert r.status_code == 200
    for marker in (MARKER_NAME, MARKER_PHONE, MARKER_EMAIL, "Oakland"):
        assert marker not in r.text
    assert {item["id"] for item in r.json()} == {str(i) for i in EXAMPLE_IDS}
    assert all(item["demo"] is True for item in r.json())
    assert client.calls == [] and called == [] and calls_before == calls_after  # no model call, no Nebius spend logged


def test_the_handler_and_the_module_have_no_session_and_no_store():
    assert set(inspect.signature(owner_demo.list_demo_requests).parameters) == {"business_id"}
    names = set(vars(demo_requests_module))
    assert not names & {"HandoffRepository", "SessionDep", "AsyncSession", "MemoryRepository", "ComponentFactory"}
    assert "nebius" not in inspect.getsource(owner_demo.list_demo_requests).lower()


async def test_four_examples_two_english_and_two_spanish_in_the_owners_shape(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.get(demo_url(bid))
    body = r.json()
    assert len(body) == 4 and sorted(i["language"] for i in body) == ["en", "en", "es", "es"]
    assert {i["status"] for i in body} == {"open", "seen", "done"}
    assert set(body[0]) == set(owner_request_fields())
    assert r.headers["cache-control"] == "no-store" and "set-cookie" not in r.headers


def owner_request_fields() -> list[str]:
    from supportbu.schemas import OwnerRequestOut

    return list(OwnerRequestOut.model_fields)


@pytest.mark.parametrize("which", ["undeclared", "malformed", "unknown"])
async def test_a_business_that_is_not_public_is_the_same_404(session_factory, which):
    async with business(session_factory) as bid:
        app = make_app(session_factory, [] if which == "undeclared" else [bid])
        target = {"undeclared": str(bid), "malformed": "not-a-uuid", "unknown": str(uuid4())}[which]
        async with http(app) as c:
            r = await c.get(f"/api/supportbu/businesses/{target}/demo-requests")
            public = await c.get(f"/api/public/businesses/{target}/supportbu", headers=GOOD)
    assert r.status_code == 404 and r.json() == public.json()


async def test_it_is_read_only_and_changes_nothing(session_factory):
    async with business(session_factory) as bid:
        await _real_row(session_factory, bid)
        async with http(make_app(session_factory, [bid])) as c:
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                assert (await c.request(method, demo_url(bid))).status_code == 405
            for suffix in ("/seen", "/done"):  # no write route exists under the demo path
                assert (await c.post(demo_url(bid) + f"/{next(iter(EXAMPLE_IDS))}{suffix}")).status_code in (404, 405)
        async with session_factory() as session:
            rows = await HandoffRepository(session).list(bid)
    assert len(rows) == 1 and rows[0].status == "open"


async def test_it_needs_no_token_and_reads_none(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            plain = await c.get(demo_url(bid))
            junk = await c.get(demo_url(bid), headers={"Authorization": "Bearer nonsense"})
            real = await c.get(owner_url(bid))  # the real owner route still wants its token
    assert plain.status_code == 200 and junk.status_code == 200
    assert [i["id"] for i in plain.json()] == [i["id"] for i in junk.json()]
    assert real.status_code == 401


async def test_without_the_hash_key_it_is_closed_and_the_per_address_limit_answers_429(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], public_ip_hash_key="")) as c:
            closed = await c.get(demo_url(bid))
        async with http(make_app(session_factory, [bid], public_per_ip_per_hour=2)) as c:
            codes = [(await c.get(demo_url(bid))).status_code for _ in range(3)]
            last = await c.get(demo_url(bid))
    assert closed.status_code == 503 and closed.json()["code"] == "public_closed"
    assert codes == [200, 200, 429] and int(last.headers["retry-after"]) > 0


def test_the_examples_are_invented():
    phones, emails = re.compile(r"^\(555\) 555-01\d\d$"), re.compile(r"^[a-z.]+@example\.com$")
    assert len(EXAMPLES) == 4
    for item in demo_requests():
        assert item.demo is True
        assert item.phone is None or phones.match(item.phone)
        assert item.email is None or emails.match(item.email)
        assert item.name and item.summary
    assert {e.id for e in EXAMPLES} == EXAMPLE_IDS and len(EXAMPLE_IDS) == 4
