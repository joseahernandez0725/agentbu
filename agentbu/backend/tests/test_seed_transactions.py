"""The seed of a business's invented year of transactions (business-data, task 11.1). Every value here is invented.

The file ``transactions.csv`` sits next to a business's ``profile.json``. These tests read the demo year from the repository (Demo Home
Repairs) and small files written to a temporary folder. Nothing here touches production.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select

from agentbu import seed
from agentbu.models import Business, BusinessProfile
from agentbu.privacy import contains_private_item
from agentbu.seed import SeedError, load_industry, read_transactions_file
from agentbu.transactions import MAX_ROWS, list_transactions

INDUSTRY = "construction"
BUSINESS = "demo-home-repairs"
HEADER = ["date", "amount", "category", "description", "row_key"]


def key(n: int) -> str:
    return hashlib.sha256(f"invented-{n}".encode()).hexdigest()


def row(n: int = 1, **over) -> list[str]:
    values = {"date": "2025-03-04", "amount": "-120.50", "category": "materials", "description": f"OAK STREET LUMBER {n}", "row_key": key(n)}
    values.update(over)
    return [values[h] for h in HEADER]


def write_business(root: Path, rows: list[list[str]], header: list[str] | None = None, name: str = "Tx Seed Test") -> Path:
    d = root / "acme" / "businesses" / "x"
    d.mkdir(parents=True, exist_ok=True)
    (d / "profile.json").write_text(
        json.dumps({"style_pack": "acme", "profile": {"name": name, "topics": ["a topic"], "hard_rules": ["r"]}}), encoding="utf-8"
    )
    with (d / "transactions.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header or HEADER)
        w.writerows(rows)
    return d / "transactions.csv"


# ---- the demo year (a file; no database) ------------------------------------------------------------------------------------------


def demo_rows():
    rows = read_transactions_file(INDUSTRY, BUSINESS, seed.DEFAULT_INDUSTRIES_DIR)
    assert rows is not None
    return rows


def test_the_demo_year_is_a_valid_file_of_cleaned_business_rows():
    rows = demo_rows()
    assert 150 < len(rows) <= MAX_ROWS
    assert len({r.row_key for r in rows}) == len(rows)
    assert all(r.date.year == 2025 for r in rows)
    assert {r.direction for r in rows} == {"in", "out"}
    assert all((r.share_cents > 0) == (r.direction == "in") for r in rows)
    # Already cleaned: the base's own check finds nothing (the marker of a removed item is not an item).
    assert not any(contains_private_item(r.description) for r in rows)


def test_the_demo_year_shows_the_slow_months_in_its_monthly_totals():
    """Replaces "the money facts of the file show the slow season" (the money-facts task was cut): the file's own monthly totals do."""
    income: dict[int, int] = defaultdict(int)
    net: dict[int, int] = defaultdict(int)
    for r in demo_rows():
        net[r.date.month] += r.share_cents
        if r.share_cents > 0:
            income[r.date.month] += r.share_cents
    assert set(income) == set(range(1, 13))  # a customer paid in every month
    slow, busy = (12, 1, 2), (6, 7, 8)
    assert max(income[m] for m in slow) < min(income[m] for m in busy) / 2
    assert sum(income[m] for m in busy) > 3 * sum(income[m] for m in slow)
    assert net[1] < 0 and net[12] < 0  # a slow winter loses money
    assert all(net[m] > 0 for m in busy)
    assert max(income, key=income.__getitem__) in busy


def test_the_demo_year_has_the_planted_items_already_removed():
    text = "\n".join(r.description for r in demo_rows())
    assert "[removed]" in text
    assert "@" not in text and "4000" not in text and "0048213" not in text


# ---- a bad file is refused, naming a line and never a value -----------------------------------------------------------------------

BAD = {
    "header": (lambda: ([row(1)], ["date", "amount", "description", "row_key"])),
    "columns": (lambda: ([["2025-03-04", "-1.00", "materials", "SHOP"]], None)),
    "date": (lambda: ([row(1, date="03/04/2025")], None)),
    "impossible date": (lambda: ([row(1, date="2025-02-30")], None)),
    "future date": (lambda: ([row(1, date="2999-01-01")], None)),
    "amount without decimals": (lambda: ([row(1, amount="-12")], None)),
    "amount with a comma": (lambda: ([row(1, amount="-1,200.00")], None)),
    "zero amount": (lambda: ([row(1, amount="0.00")], None)),
    "category": (lambda: ([row(1, category="Materials")], None)),
    "key short": (lambda: ([row(1, row_key="abc123")], None)),
    "key uppercase": (lambda: ([row(1, row_key=key(1).upper())], None)),
    "empty description": (lambda: ([row(1, description="")], None)),
    "long description": (lambda: ([row(1, description="X" * 121)], None)),
    "a card number": (lambda: ([row(1, description="PAINT SUPPLY CARD 4000 1234 5678 9010")], None)),
    "a long number": (lambda: ([row(1, description="REF 903456789")], None)),
    "an email": (lambda: ([row(1, description="PAID billing@oakmeadow.example.test")], None)),
    "a phone": (lambda: ([row(1, description="CALL (555) 555-0142")], None)),
    "an account": (lambda: ([row(1, description="DEPOSIT ACCT 0048213")], None)),
    "a repeated key": (lambda: ([row(1), row(2, row_key=key(1))], None)),
    "too many rows": (lambda: ([row(n) for n in range(1, MAX_ROWS + 2)], None)),
}


@pytest.mark.parametrize("name", list(BAD))
def test_a_bad_file_is_refused_and_the_message_names_no_value(tmp_path, name):
    rows, header = BAD[name]()
    path = write_business(tmp_path, rows, header)
    with pytest.raises(SeedError) as info:
        read_transactions_file("acme", "x", tmp_path)
    message = str(info.value)
    assert str(path.parent) in message or "transactions" in message
    for secret in ("4000", "0048213", "903456789", "billing@", "555", "-12.00", "120.50", "OAK STREET"):
        assert secret not in message


def test_a_business_without_the_file_has_no_transactions(tmp_path):
    write_business(tmp_path, [row(1)])
    (tmp_path / "acme" / "businesses" / "x" / "transactions.csv").unlink()
    assert read_transactions_file("acme", "x", tmp_path) is None


def test_the_names_of_the_folders_are_checked():
    with pytest.raises(SeedError):
        read_transactions_file(INDUSTRY, "../x", seed.DEFAULT_INDUSTRIES_DIR)


def test_the_amount_is_read_as_signed_integer_cents(tmp_path):
    write_business(tmp_path, [row(1, amount="-1234567.89"), row(2, amount="0.01"), row(3, amount="-0.99")])
    rows = read_transactions_file("acme", "x", tmp_path)
    assert [(r.share_cents, r.direction) for r in rows] == [(-123456789, "out"), (1, "in"), (-99, "out")]
    assert all(isinstance(r.share_cents, int) for r in rows)


# ---- the database (the test database) ---------------------------------------------------------------------------------------------


@pytest.fixture
async def session(session_factory):
    created: list = []
    async with session_factory() as s:
        s.info["created"] = created
        yield s
    async with session_factory() as s:
        await s.execute(delete(Business).where(Business.id.in_(created)))
        await s.commit()


async def load(session, *args, **kwargs):
    results = await load_industry(session, *args, **kwargs)
    session.info["created"].extend(r.business_id for r in results)
    return results


@pytest.mark.integration
async def test_seeding_the_demo_year_twice_stores_it_once(session, session_factory):
    expected = demo_rows()
    first = await load(session, INDUSTRY, BUSINESS)
    second = await load(session, INDUSTRY, BUSINESS)
    assert first[0].created is True and second[0].created is False
    assert first[0].business_id == second[0].business_id
    a, b = first[0].transactions, second[0].transactions
    assert (a.stored, a.replaced, a.unchanged) == (len(expected), 0, 0)
    assert (b.stored, b.replaced, b.unchanged) == (0, 0, len(expected))
    async with session_factory() as s:
        stored = await list_transactions(s, first[0].business_id)
    assert sorted((r.row_key, r.date, r.direction, r.share_cents, r.description) for r in stored) == sorted(
        (r.row_key, r.date, r.direction, r.share_cents, r.description) for r in expected
    )


@pytest.mark.integration
async def test_a_changed_row_is_replaced_and_never_added(session, session_factory, tmp_path):
    path = write_business(tmp_path, [row(1), row(2)])
    first = await load(session, "acme", "x", tmp_path)
    assert (first[0].transactions.stored, first[0].transactions.unchanged) == (2, 0)
    write_business(tmp_path, [row(1), row(2, amount="-99.99", description="OAK STREET LUMBER AGAIN")])
    second = await load(session, "acme", "x", tmp_path)
    t = second[0].transactions
    assert (t.stored, t.replaced, t.unchanged) == (0, 1, 1)
    async with session_factory() as s:
        stored = {r.row_key: r for r in await list_transactions(s, first[0].business_id)}
    assert len(stored) == 2 and stored[key(2)].share_cents == -9999 and stored[key(2)].description == "OAK STREET LUMBER AGAIN"
    assert path.exists()


@pytest.mark.integration
async def test_a_bad_file_writes_nothing(session, session_factory, tmp_path):
    write_business(tmp_path, [row(1), row(2, description="CARD 4000 1234 5678 9010")], name="Tx Seed Refused")
    with pytest.raises(SeedError):
        await load_industry(session, "acme", None, tmp_path)
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(BusinessProfile).where(BusinessProfile.name == "Tx Seed Refused")) == 0
