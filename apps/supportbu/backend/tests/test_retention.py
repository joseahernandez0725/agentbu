"""Retention (Requirement 10.5 to 10.7, Question 10): this app's quote requests are deleted 24 hours after they were made for a demo
business (or when the request itself is marked demo), and 30 days after for a real business; nothing else is touched. Property P8."""
from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from agentbu.models import OwnerHandoff
from app_support import new_business, remove
from supportbu.retention import DEMO_RETENTION, REAL_RETENTION, purge_expired, retention_for

pytestmark = pytest.mark.integration


async def _insert(session_factory, rows):
    async with session_factory() as session:
        made = []
        for row in rows:
            business_id, app, kind, created = row[:4]
            details = {"demo": row[4]} if len(row) > 4 else {}
            item = OwnerHandoff(business_id=business_id, app=app, kind=kind, summary="s", details=details, created_at=created)
            session.add(item)
            made.append(item)
        await session.commit()
        return [(m.id, m.business_id, m.app, m.kind, m.created_at, m.details.get("demo") is True) for m in made]


async def _ids(session_factory, business_id):
    async with session_factory() as session:
        return set(await session.scalars(select(OwnerHandoff.id).where(OwnerHandoff.business_id == business_id)))


def test_the_two_retentions():
    assert DEMO_RETENTION == dt.timedelta(hours=24) and REAL_RETENTION == dt.timedelta(days=30)
    assert retention_for(demo_business=True, item_demo=False) == DEMO_RETENTION
    assert retention_for(demo_business=False, item_demo=True) == DEMO_RETENTION
    assert retention_for(demo_business=False, item_demo=False) == REAL_RETENTION


async def test_one_minute_either_side_of_24_hours(session_factory):
    a = await new_business(session_factory, name="Retention edge")
    try:
        now = dt.datetime.now(dt.UTC)
        young, old = await _insert(session_factory, [(a, "supportbu", "quote_request", now - DEMO_RETENTION + dt.timedelta(minutes=1)),
                                                     (a, "supportbu", "quote_request", now - DEMO_RETENTION - dt.timedelta(minutes=1))])
        async with session_factory() as session:
            assert await purge_expired(session, a, demo_business=True, now=now) == 1
        assert await _ids(session_factory, a) == {young[0]}
    finally:
        await remove(session_factory, a)


async def test_a_real_business_keeps_its_requests_30_days(session_factory):
    a = await new_business(session_factory, name="Retention real")
    try:
        now = dt.datetime.now(dt.UTC)
        rows = await _insert(session_factory, [
            (a, "supportbu", "quote_request", now - dt.timedelta(days=2)),  # past 24 hours: kept for a real business
            (a, "supportbu", "quote_request", now - REAL_RETENTION + dt.timedelta(minutes=1)),
            (a, "supportbu", "quote_request", now - REAL_RETENTION - dt.timedelta(minutes=1)),
            (a, "supportbu", "quote_request", now - dt.timedelta(days=2), True),  # a demo request: 24 hours wherever it is
        ])
        async with session_factory() as session:
            assert await purge_expired(session, a, demo_business=False, now=now) == 2
        assert await _ids(session_factory, a) == {rows[0][0], rows[1][0]}
    finally:
        await remove(session_factory, a)


_age = st.one_of(st.floats(0, 23.5), st.floats(24.5, 24 * 29.5), st.floats(24 * 30.5, 24 * 60))


@settings(max_examples=25, deadline=None)
@given(demo_business=st.booleans(),
       items=st.lists(st.tuples(st.booleans(), st.sampled_from(["supportbu", "another-app"]),
                                st.sampled_from(["quote_request", "post_approval"]), _age, st.booleans()), max_size=10))
async def test_p8_only_expired_quote_requests_of_this_app_and_business_are_deleted(session_factory, demo_business, items):
    a = await new_business(session_factory, name="Retention A")
    b = await new_business(session_factory, name="Retention B")
    try:
        now = dt.datetime.now(dt.UTC)
        made = await _insert(session_factory, [(a if in_a else b, app, kind, now - dt.timedelta(hours=age), item_demo)
                                               for in_a, app, kind, age, item_demo in items])
        async with session_factory() as session:
            await purge_expired(session, a, demo_business=demo_business, now=now)

        def expired(m) -> bool:
            keep = DEMO_RETENTION if demo_business or m[5] else REAL_RETENTION
            return m[2] == "supportbu" and m[3] == "quote_request" and m[4] < now - keep

        assert await _ids(session_factory, a) == {m[0] for m in made if m[1] == a and not expired(m)}
        assert await _ids(session_factory, b) == {m[0] for m in made if m[1] == b}
    finally:
        await remove(session_factory, a, b)
