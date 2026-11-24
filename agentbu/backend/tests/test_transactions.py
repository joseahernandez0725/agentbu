"""Transactions in the base (business-data, task 8, minimal version): ``POST /api/transactions``, the privacy check and the storage.

Everything here is invented. The planted private items are shaped like a card, a number, a phone, an email and an account, and none is
real. The route is tested with the base only (no app): the token of a business, the capture budget, the check order, the five-field row,
replace-not-add by Row_Key, and no value in any error body or log.
"""
from __future__ import annotations

import ast
import datetime as dt
import hashlib
import logging
import re
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, func, select

from agentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository
from agentbu.limits import AppLimits
from agentbu.models import Business, Transaction
from agentbu.privacy import MARKER, clean, contains_private_item
from agentbu.transactions import (
    DuplicateRowKey,
    InvalidTransactionError,
    PrivateDataInDescription,
    TransactionRow,
    list_transactions,
    upsert_transactions,
    validate_rows,
)

from business_support import temp_business

PACKAGE = Path(__file__).resolve().parents[1] / "agentbu"
TODAY = dt.date(2026, 3, 1)

# Invented items, one of each shape the code layer removes.
PLANTED = [
    "PAYMENT 4000 1234 5678 9010 COFFEE",       # a card
    "REF 900-12-3456 ACME",                      # nine digits
    "CALL (555) 555-0142 PAINT STORE",           # a phone
    "CALL 555-0142",                             # a seven-digit phone
    "ORDER jane.doe@example.test LUMBER",        # an email
    "acct 55555123 PLUMBING",                    # an account label with digits
    "ROUTING 000000000 BANK",                    # a routing number
    "55555acct 55555",                           # items that touch
    "x@y.test" + "z@w.test",                     # two glued emails
]


def key(i: int | str) -> str:
    return hashlib.sha256(f"row-{i}".encode()).hexdigest()


def row(i: int | str = 1, *, cents: int = -4500, description: str = "THE HOME DEPOT #0623", date: str = "2026-02-01", direction: str = "out") -> dict:
    return {"date": date, "direction": direction, "share_cents": cents, "description": description, "row_key": key(i)}


def tr(i: int | str = 1, *, cents: int = -4500, description: str = "THE HOME DEPOT #0623", date: dt.date = dt.date(2026, 2, 1), direction: str = "out") -> TransactionRow:
    return TransactionRow(key(i), date, direction, cents, description)


# -- the privacy check (no database) ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", PLANTED)
def test_the_privacy_check_finds_a_planted_item(text):
    assert contains_private_item(text), text


@pytest.mark.parametrize(
    "text",
    ["THE HOME DEPOT #0623", "STORE 0623", "CHECK 1042", "INVOICE 4471", "customer payment", f"REF {MARKER} ACME", "ACCOUNTANT FEES", "acct summary", "", "x"],
)
def test_the_privacy_check_lets_a_cleaned_description_through(text):
    assert not contains_private_item(text), text


def test_the_marker_cannot_hide_an_item_and_a_clean_result_is_clean():
    assert contains_private_item(f"{MARKER}4000 1234 5678 9010")
    assert contains_private_item(f"a{MARKER}b@c.test")
    for text in PLANTED:
        once = clean(text)
        assert once.removed.total >= 1
        assert not contains_private_item(once.cleaned), text  # the module's output is accepted by the base
        assert clean(once.cleaned).cleaned == once.cleaned  # idempotent


def test_a_digit_of_any_script_counts_as_a_digit():
    arabic_indic = "".join(chr(0x0660 + int(d)) for d in "123456789")
    assert contains_private_item(f"REF {arabic_indic}")
    assert contains_private_item("REF " + "１２３４５６７８９")  # full-width


@given(st.text(max_size=120))
@settings(max_examples=200, deadline=None)
def test_the_privacy_check_is_total_and_idempotent(text):
    result = clean(text)
    assert clean(result.cleaned).cleaned == result.cleaned
    assert isinstance(contains_private_item(text), bool)


# -- validation (no database) ----------------------------------------------------------------------------------------------------


def test_validation_names_no_value():
    cases = [
        ([tr(1, description="CARD 4000 1234 5678 9010")], PrivateDataInDescription),
        ([tr(1), tr(1)], DuplicateRowKey),
        ([], InvalidTransactionError),
        ([tr(i) for i in range(501)], InvalidTransactionError),
        ([tr(1, date=dt.date(1999, 12, 31))], InvalidTransactionError),
        ([tr(1, date=dt.date(2026, 3, 3))], InvalidTransactionError),  # after tomorrow
        ([tr(1, cents=1_000_000_000)], InvalidTransactionError),
        ([tr(1, description="")], InvalidTransactionError),
        ([tr(1, description="x" * 121)], InvalidTransactionError),
        ([tr(1, description="a\nb")], InvalidTransactionError),
        ([tr(1, direction="sideways")], InvalidTransactionError),
    ]
    for rows, error in cases:
        with pytest.raises(error) as caught:
            validate_rows(rows, today=TODAY)
        text = str(caught.value)
        assert "4000" not in text and "HOME DEPOT" not in text and "4500" not in text and key(1) not in text


def test_validation_accepts_the_edges():
    validate_rows([tr(1, date=dt.date(2000, 1, 1)), tr(2, date=dt.date(2026, 3, 2)), tr(3, cents=999_999_999), tr(4, cents=-999_999_999), tr(5, description="x" * 120)], today=TODAY)
    validate_rows([tr(i) for i in range(500)], today=TODAY)


def test_a_row_hides_its_description_and_amount_from_repr():
    text = repr(tr(1, description="SECRET DESCRIPTION", cents=-123456))
    assert "SECRET" not in text and "123456" not in text


def test_the_new_money_code_has_no_float_and_does_not_log():
    for name in ("privacy.py", "transactions.py", "api/transactions.py"):
        tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"float", "print"}, f"{name}: {node.func.id}( on money or text"
            if isinstance(node, ast.Import):
                assert not any(a.name == "logging" for a in node.names), f"{name} imports logging"
            if isinstance(node, ast.ImportFrom):
                assert node.module != "logging", f"{name} imports logging"
        assert "Numeric" not in (PACKAGE / name).read_text(encoding="utf-8") and "Decimal" not in (PACKAGE / name).read_text(encoding="utf-8")


# (The base's scan for app names, `test_agnostic_base.py`, covers the new code; this file names no app.)


# -- the route and the storage (test database) ----------------------------------------------------------------------------------


pytestmark_db = pytest.mark.integration


def make_app(session_factory, **limits):
    return create_app(session_factory, limits=AppLimits(**limits))


def http(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def token_for(session_factory, business_id, label="extension") -> str:
    async with session_factory() as session:
        return (await TokenRepository(session).issue(business_id, label)).token


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def stored(session_factory, business_id) -> list[TransactionRow]:
    async with session_factory() as session:
        return await list_transactions(session, business_id)


@pytest.mark.integration
async def test_a_valid_request_stores_the_rows_and_answers_the_counts(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory)) as c:
            response = await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1), row(2, cents=250000, direction="in", description="customer payment")]})
        assert response.status_code == 200
        assert response.json() == {"stored": 2, "replaced": 0, "unchanged": 0}
        rows = await stored(session_factory, bid)
        assert {(r.row_key, r.direction, r.share_cents, r.description) for r in rows} == {
            (key(1), "out", -4500, "THE HOME DEPOT #0623"), (key(2), "in", 250000, "customer payment"),
        }


@pytest.mark.integration
async def test_the_same_batch_twice_is_unchanged_and_a_new_share_replaces_it(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        batch = [row(i, cents=-1000 * i) for i in range(1, 6)]
        async with http(make_app(session_factory)) as c:
            first = await c.post("/api/transactions", headers=auth(token), json={"rows": batch})
            second = await c.post("/api/transactions", headers=auth(token), json={"rows": batch})
            # The owner sets a new percentage: the same bank rows, a new share. The count stays 5 and the total is the new one.
            changed = [row(i, cents=-600 * i) for i in range(1, 6)]
            third = await c.post("/api/transactions", headers=auth(token), json={"rows": changed})
            fourth = await c.post("/api/transactions", headers=auth(token), json={"rows": changed})
        assert first.json() == {"stored": 5, "replaced": 0, "unchanged": 0}
        assert second.json() == {"stored": 0, "replaced": 0, "unchanged": 5}
        assert third.json() == {"stored": 0, "replaced": 5, "unchanged": 0}
        assert fourth.json() == {"stored": 0, "replaced": 0, "unchanged": 5}
        rows = await stored(session_factory, bid)
        assert len(rows) == 5
        assert sum(r.share_cents for r in rows) == -600 * (1 + 2 + 3 + 4 + 5)  # not the sum of both sends


@pytest.mark.integration
async def test_a_mixed_batch_counts_new_changed_and_same(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory)) as c:
            await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1), row(2), row(3)]})
            response = await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1), row(2, cents=-1), row(3, description="ANOTHER NAME"), row(4)]})
        assert response.json() == {"stored": 1, "replaced": 2, "unchanged": 1}
        assert len(await stored(session_factory, bid)) == 4


@pytest.mark.integration
@pytest.mark.parametrize("planted", PLANTED)
async def test_one_planted_item_refuses_the_whole_request_and_stores_nothing(session_factory, planted):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory)) as c:
            response = await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1), row(2, description=planted), row(3)]})
        assert response.status_code == 422
        body = response.text
        assert response.json()["code"] == "private_data_in_description"
        for needle in (planted, "4000", "55555", "jane.doe", key(2), "HOME DEPOT"):
            assert needle not in body
        assert await stored(session_factory, bid) == []


@pytest.mark.integration
async def test_authentication_comes_first_and_stores_nothing(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        good = await token_for(session_factory, bid)
        revoked = await token_for(session_factory, bid)
        async with session_factory() as session:
            repo = TokenRepository(session)
            (info,) = [t for t in await repo.list_for_business(bid) if t.label == "extension"][:1]
        async with http(make_app(session_factory)) as c:
            body = {"rows": [row(1)]}
            for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic abc"}, {"Authorization": good[:-3] + "xyz"}):
                response = await c.post("/api/transactions", headers=headers, json=body)
                assert response.status_code == 401, headers
            # A token with another label is refused (403): the capture channel is the `extension` one.
            for label in ("pwa", "mcp"):
                other = await token_for(session_factory, bid, label)
                assert (await c.post("/api/transactions", headers=auth(other), json=body)).status_code == 403
            # Authentication wins over a bad body (401 before 422).
            assert (await c.post("/api/transactions", headers={}, json={"rows": "x"})).status_code == 401
        assert await stored(session_factory, bid) == []
        del revoked, info


@pytest.mark.integration
async def test_the_business_comes_from_the_token_and_no_other_business_is_touched(session_factory):
    async with temp_business(session_factory, name="First Co") as (_, _, first), temp_business(session_factory, name="Second Co") as (_, _, second):
        t1, t2 = await token_for(session_factory, first), await token_for(session_factory, second)
        async with http(make_app(session_factory)) as c:
            # The same Row_Key in two businesses is two rows (the key is unique per business).
            await c.post("/api/transactions", headers=auth(t1), json={"rows": [row(1, cents=-100)]})
            await c.post("/api/transactions", headers=auth(t2), json={"rows": [row(1, cents=-999)]})
            # A body that names a business is refused: the business is not an input.
            bad = await c.post("/api/transactions", headers=auth(t1), json={"business_id": str(second), "rows": [row(2)]})
            assert bad.status_code == 422
        assert [r.share_cents for r in await stored(session_factory, first)] == [-100]
        assert [r.share_cents for r in await stored(session_factory, second)] == [-999]


@pytest.mark.integration
@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: {**r, "share_cents": -45.5},           # a float
        lambda r: {**r, "share_cents": -45.0},           # a float that looks whole
        lambda r: {**r, "share_cents": "-4500"},         # a string
        lambda r: {**r, "share_cents": True},            # a boolean
        lambda r: {**r, "share_cents": 1_000_000_000},   # too large
        lambda r: {**r, "category": "other"},            # a category
        lambda r: {**r, "percent": 60},                  # a percentage
        lambda r: {**r, "amount": "-45.00"},             # an original amount
        lambda r: {**r, "label": "business"},            # a label
        lambda r: {**r, "direction": "sideways"},
        lambda r: {**r, "date": "2026-02-30"},           # not a date
        lambda r: {**r, "date": "1999-12-31"},           # before 2000
        lambda r: {**r, "date": "2100-01-01"},           # after tomorrow
        lambda r: {**r, "date": "02/01/2026"},
        lambda r: {**r, "row_key": "ABC"},               # a bad Row_Key
        lambda r: {**r, "row_key": "A" * 64},            # upper case
        lambda r: {**r, "description": ""},
        lambda r: {**r, "description": "x" * 121},
        lambda r: {**r, "description": "tab\there"},
        lambda r: {k: v for k, v in r.items() if k != "row_key"},
    ],
)
async def test_a_row_that_is_not_exactly_the_five_fields_is_refused_with_no_echo(session_factory, mutate):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory)) as c:
            response = await c.post("/api/transactions", headers=auth(token), json={"rows": [mutate(row(1, description="THE HOME DEPOT #0623"))]})
        assert response.status_code == 422
        assert "HOME DEPOT" not in response.text and "4500" not in response.text and key(1) not in response.text
        assert await stored(session_factory, bid) == []


@pytest.mark.integration
async def test_size_limits_and_a_repeated_row_key(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory, captures_per_hour=100)) as c:
            assert (await c.post("/api/transactions", headers=auth(token), json={"rows": []})).status_code == 422
            assert (await c.post("/api/transactions", headers=auth(token), json={"rows": [row(i) for i in range(501)]})).status_code == 422
            assert (await c.post("/api/transactions", headers=auth(token), json={})).status_code == 422
            repeated = await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1), row(1, cents=-1)]})
            assert repeated.status_code == 422 and repeated.json()["code"] == "duplicate_row_key"
            assert (await c.post("/api/transactions", headers=auth(token), json={"rows": [row(i) for i in range(500)]})).json() == {"stored": 500, "replaced": 0, "unchanged": 0}
        assert len(await stored(session_factory, bid)) == 500


@pytest.mark.integration
async def test_the_rate_limit_is_the_capture_budget(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        async with http(make_app(session_factory, captures_per_hour=2)) as c:
            assert (await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1)]})).status_code == 200
            assert (await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1)]})).status_code == 200
            third = await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1)]})
        assert third.status_code == 429 and third.json()["code"] == "rate_limited"


@pytest.mark.integration
async def test_a_request_logs_neither_the_description_nor_the_amount(session_factory, caplog):
    async with temp_business(session_factory) as (_, _, bid):
        token = await token_for(session_factory, bid)
        caplog.set_level(logging.DEBUG)
        async with http(make_app(session_factory)) as c:
            await c.post("/api/transactions", headers=auth(token), json={"rows": [row(1, description="UNIQUE-DESCRIPTION-ZQ", cents=-987654)]})
            await c.post("/api/transactions", headers=auth(token), json={"rows": [row(2, description="UNIQUE-DESCRIPTION-ZQ 4000 1234 5678 9010", cents=-987654)]})
        logged = "\n".join(r.getMessage() for r in caplog.records)
        for needle in ("UNIQUE-DESCRIPTION", "987654", "4000 1234", key(1), token):
            assert needle not in logged


@pytest.mark.integration
async def test_the_table_has_the_constraints_and_cascades_with_the_business(session_factory):
    async with session_factory() as session:
        business = Business(style_pack="acme")
        session.add(business)
        await session.commit()
        bid = business.id
    try:
        async with session_factory() as session:
            await upsert_transactions(session, bid, [tr(1)])
        async with session_factory() as session:
            session.add(Transaction(business_id=bid, row_key=key(1), date=dt.date(2026, 2, 1), direction="out", share_cents=1, description="dup"))
            with pytest.raises(Exception):
                await session.commit()  # unique (business, row_key)
        async with session_factory() as session:
            session.add(Transaction(business_id=bid, row_key=key(2), date=dt.date(2026, 2, 1), direction="sideways", share_cents=1, description="x"))
            with pytest.raises(Exception):
                await session.commit()  # check constraint on the direction
    finally:
        async with session_factory() as session:
            await session.execute(delete(Business).where(Business.id == bid))
            await session.commit()
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Transaction).where(Transaction.business_id == bid)) == 0  # cascade


@pytest.mark.integration
async def test_an_unknown_business_is_a_plain_not_found_and_stores_nothing(session_factory):
    async with session_factory() as session:
        with pytest.raises(Exception) as caught:
            await upsert_transactions(session, uuid4(), [tr(1)])
        assert "HOME DEPOT" not in str(caught.value)


# Feature: business-data, Property B10
# Storage replaces and never adds; a planted item is refused with nothing stored; amounts and descriptions round-trip.
_description = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126, blacklist_characters="@"), min_size=1, max_size=40).filter(lambda t: not contains_private_item(t))
_share = st.integers(min_value=-999_999_999, max_value=999_999_999)
_row = st.tuples(st.integers(0, 12), _share, _description, st.sampled_from(["in", "out"]), st.dates(min_value=dt.date(2000, 1, 1), max_value=dt.date(2026, 3, 1)))


def _rows(items):
    unique = {}
    for i, cents, description, direction, date in items:
        unique[key(i)] = TransactionRow(key(i), date, direction, cents, description)
    return list(unique.values())


@settings(max_examples=100, deadline=None)
@given(first=st.lists(_row, min_size=1, max_size=12), second=st.lists(_row, min_size=1, max_size=12))
@pytest.mark.integration
async def test_b10_storage_replaces_never_adds(session_factory, first, second):
    async with temp_business(session_factory) as (_, _, bid):
        a, b = _rows(first), _rows(second)
        async with session_factory() as session:
            one = await upsert_transactions(session, bid, a)
        assert (one.stored, one.replaced, one.unchanged) == (len(a), 0, 0)
        async with session_factory() as session:
            again = await upsert_transactions(session, bid, a)
        assert (again.stored, again.replaced, again.unchanged) == (0, 0, len(a))  # the same rows twice change nothing
        async with session_factory() as session:
            two = await upsert_transactions(session, bid, b)
        keys_a, keys_b = {r.row_key for r in a}, {r.row_key for r in b}
        assert two.stored == len(keys_b - keys_a)
        assert two.replaced + two.unchanged == len(keys_b & keys_a)
        final = {r.row_key: r for r in await stored(session_factory, bid)}
        assert set(final) == keys_a | keys_b  # the same bank row never counts twice
        for r in b:  # the last send wins, and every value round-trips exactly
            assert (final[r.row_key].share_cents, final[r.row_key].description, final[r.row_key].direction, final[r.row_key].date) == (r.share_cents, r.description, r.direction, r.date)
        total = sum(r.share_cents for r in final.values())
        expected = {**{r.row_key: r for r in a}, **{r.row_key: r for r in b}}
        assert total == sum(r.share_cents for r in expected.values())


@settings(max_examples=100, deadline=None)
@given(rows=st.lists(_row, min_size=1, max_size=8), where=st.integers(0, 7), planted=st.sampled_from(PLANTED))
@pytest.mark.integration
async def test_b10_a_planted_item_anywhere_refuses_everything(session_factory, rows, where, planted):
    async with temp_business(session_factory) as (_, _, bid):
        good = _rows(rows)
        bad = TransactionRow(key("planted"), dt.date(2026, 2, 1), "out", -1, planted)
        batch = good[: where % (len(good) + 1)] + [bad] + good[where % (len(good) + 1) :]
        async with session_factory() as session:
            with pytest.raises(PrivateDataInDescription):
                await upsert_transactions(session, bid, batch)
        assert await stored(session_factory, bid) == []


def test_there_is_no_floating_point_money_in_the_stored_values():
    column = Transaction.__table__.c.share_cents
    assert re.search(r"BIGINT|BigInteger", str(column.type), re.I)
