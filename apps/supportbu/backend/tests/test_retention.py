"""Retention (Requirement 10.5 to 10.7): this app's quote requests of a demo business are deleted 24 hours after they were made,
and nothing else is touched. Property P8."""
from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from agentbu.models import OwnerHandoff
from app_support import new_business, remove
from supportbu.retention import DEMO_RETENTION, purge_expired

pytestmark = pytest.mark.integration


async def _insert(session_factory, rows):
    async with session_factory() as session:
        made = []
        for business_id, app, kind, created in rows:
            item = OwnerHandoff(business_id=business_id, app=app, kind=kind, summary="s", details={}, created_at=created)
            session.add(item)
            made.append(item)
        await session.commit()
        return [(m.id, m.business_id, m.app, m.kind, m.created_at) for m in made]


async def _ids(session_factory, business_id):
    async with session_factory() as session:
        return set(await session.scalars(select(OwnerHandoff.id).where(OwnerHandoff.business_id == business_id)))


async def test_one_minute_either_side_of_24_hours(session_factory):
    a = await new_business(session_factory, name="Retention edge")
    try:
        now = dt.datetime.now(dt.UTC)
        young, old = await _insert(session_factory, [(a, "supportbu", "quote_request", now - DEMO_RETENTION + dt.timedelta(minutes=1)),
                                                     (a, "supportbu", "quote_request", now - DEMO_RETENTION - dt.timedelta(minutes=1))])
        async with session_factory() as session:
            assert await purge_expired(session, a, now=now) == 1
        assert await _ids(session_factory, a) == {young[0]}
    finally:
        await remove(session_factory, a)


_age = st.one_of(st.floats(0, 23.5), st.floats(24.5, 72))


@settings(max_examples=25, deadline=None)
@given(items=st.lists(st.tuples(st.booleans(), st.sampled_from(["supportbu", "another-app"]),
                                st.sampled_from(["quote_request", "post_approval"]), _age), max_size=10))
async def test_p8_only_expired_quote_requests_of_this_app_and_business_are_deleted(session_factory, items):
    a = await new_business(session_factory, name="Retention A")
    b = await new_business(session_factory, name="Retention B")
    try:
        now = dt.datetime.now(dt.UTC)
        made = await _insert(session_factory, [(a if in_a else b, app, kind, now - dt.timedelta(hours=age))
                                               for in_a, app, kind, age in items])
        async with session_factory() as session:
            await purge_expired(session, a, now=now)
        expected_a = {m[0] for m in made if m[1] == a and not (m[2] == "supportbu" and m[3] == "quote_request"
                                                                 and m[4] < now - DEMO_RETENTION)}
        assert await _ids(session_factory, a) == expected_a
        assert await _ids(session_factory, b) == {m[0] for m in made if m[1] == b}
    finally:
        await remove(session_factory, a, b)
