"""The owner's routes (Requirement 8) behind ``PWA_AUTH``, and Property P4: a token sees only its business's quote requests."""
from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from agentbu.auth.tokens import TokenRepository
from agentbu.tools.handoff import HandoffRepository
from app_support import http, make_app, new_business, owner_url, remove

pytestmark = pytest.mark.integration


async def _token(session_factory, business_id: UUID, label: str = "pwa") -> dict[str, str]:
    async with session_factory() as session:
        issued = await TokenRepository(session).issue(business_id, label)
    return {"Authorization": f"Bearer {issued.token}"}


async def _item(session_factory, business_id: UUID, *, app: str = "supportbu", kind: str = "quote_request", **details):
    async with session_factory() as session:
        made = await HandoffRepository(session).create(
            business_id, app=app, kind=kind, summary="Fix a door, Sunnyvale, Monday",
            details={"job": "Fix a door", "area": "Sunnyvale", "when": "Monday", "name": "Ana Ruiz",
                     "email": "ana@example.com", "language": "es", "demo": True, "incomplete": False, **details},
        )
    return made.id


async def test_list_open_seen_done_and_the_status_machine(session_factory):
    bid = await new_business(session_factory, name="Owner view A")
    try:
        first = await _item(session_factory, bid)
        second = await _item(session_factory, bid)
        auth = await _token(session_factory, bid)
        async with http(make_app(session_factory, [])) as c:
            listed = (await c.get(owner_url(bid), headers=auth)).json()
            assert [r["id"] for r in listed] == [str(second), str(first)]  # newest first
            one = (await c.get(owner_url(bid, f"/{first}"), headers=auth)).json()
            assert (one["job"], one["email"], one["language"], one["demo"], one["status"]) == ("Fix a door", "ana@example.com", "es", True, "open")
            assert (await c.post(owner_url(bid, f"/{first}/seen"), headers=auth)).json()["status"] == "seen"
            assert (await c.post(owner_url(bid, f"/{first}/done"), headers=auth)).json()["status"] == "done"
            again = await c.post(owner_url(bid, f"/{first}/seen"), headers=auth)
            assert again.status_code == 409 and again.json()["code"] == "conflict"
            assert [r["id"] for r in (await c.get(owner_url(bid) + "?status=open", headers=auth)).json()] == [str(second)]
    finally:
        await remove(session_factory, bid)


async def test_the_owner_routes_need_the_owners_pwa_token(session_factory):
    a = await new_business(session_factory, name="Owner view B")
    b = await new_business(session_factory, name="Owner view C")
    try:
        item = await _item(session_factory, a)
        async with http(make_app(session_factory, [])) as c:
            assert (await c.get(owner_url(a))).status_code == 401
            assert (await c.get(owner_url(a), headers={"Authorization": "Bearer nonsense"})).status_code == 401
            assert (await c.get(owner_url(a), headers=await _token(session_factory, a, "mcp"))).status_code == 403
            other = await _token(session_factory, b)
            assert (await c.get(owner_url(a), headers=other)).status_code == 404
            assert (await c.get(owner_url(a, f"/{item}"), headers=other)).status_code == 404
            assert (await c.get("/api/supportbu/businesses/not-a-uuid/requests", headers=other)).status_code == 404
    finally:
        await remove(session_factory, a, b)


async def test_another_apps_item_is_neither_listed_nor_opened(session_factory):
    bid = await new_business(session_factory, name="Owner view D")
    try:
        foreign = await _item(session_factory, bid, app="another-app")
        other_kind = await _item(session_factory, bid, kind="post_approval")
        auth = await _token(session_factory, bid)
        async with http(make_app(session_factory, [])) as c:
            assert (await c.get(owner_url(bid), headers=auth)).json() == []
            for hidden in (foreign, other_kind):
                assert (await c.get(owner_url(bid, f"/{hidden}"), headers=auth)).status_code == 404
                assert (await c.post(owner_url(bid, f"/{hidden}/done"), headers=auth)).status_code == 404
            assert (await c.get(owner_url(bid, f"/{uuid4()}"), headers=auth)).status_code == 404
    finally:
        await remove(session_factory, bid)


_items = st.lists(st.tuples(st.booleans(), st.sampled_from(["supportbu", "another-app"]),
                            st.sampled_from(["quote_request", "post_approval"])), max_size=6)


@settings(max_examples=15, deadline=None)
@given(items=_items)
async def test_p4_a_token_sees_only_its_business_quote_requests(session_factory, items):
    a = await new_business(session_factory, name="Owner P4 A")
    b = await new_business(session_factory, name="Owner P4 B")
    try:
        made = [(in_a, app, kind, await _item(session_factory, a if in_a else b, app=app, kind=kind)) for in_a, app, kind in items]
        auth = await _token(session_factory, a)
        async with http(make_app(session_factory, [])) as c:
            listed = {r["id"] for r in (await c.get(owner_url(a), headers=auth)).json()}
            expected = {str(i) for in_a, app, kind, i in made if in_a and app == "supportbu" and kind == "quote_request"}
            assert listed == expected
            for in_a, app, kind, item in made:
                if str(item) not in expected:
                    target = a if in_a else b
                    assert (await c.get(owner_url(a, f"/{item}"), headers=auth)).status_code == 404
                    if target == b:
                        assert (await c.get(owner_url(b, f"/{item}"), headers=auth)).status_code == 404
    finally:
        await remove(session_factory, a, b)
