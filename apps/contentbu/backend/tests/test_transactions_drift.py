"""Drift tests between the private-capture module (this app's) and the base's transaction code (business-data, task 8).

The module cleans a bank description on the owner's computer; the base repeats the rule on receipt (``agentbu.privacy``). Both are held to
one file of invented examples, and the Row_Keys of the module are valid keys for the base. Only this suite can read both sides: the base
names no app and the module imports nothing of the base.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re

import pytest

from agentbu.privacy import MARKER, clean, contains_private_item
from agentbu.transactions import TransactionRow, validate_rows

from repo_paths import REPO

SHARED = REPO / "apps" / "contentbu" / "private-capture" / "tests" / "shared"
EXAMPLES = json.loads((SHARED / "code-layer-examples.json").read_text(encoding="utf-8"))
VECTORS = json.loads((SHARED / "row-key-vectors.json").read_text(encoding="utf-8"))["vectors"]
CATEGORIES_TS = (REPO / "apps" / "contentbu" / "private-capture" / "src" / "transactions" / "types.ts").read_text(encoding="utf-8")


@pytest.mark.parametrize("example", EXAMPLES["remove"], ids=lambda e: e["input"][:40])
def test_the_base_removes_what_the_module_removes(example):
    assert clean(example["input"]).cleaned == example["expected"]
    assert contains_private_item(example["input"])
    # What the module made of it is accepted by the base (no item left, the marker is not one).
    assert not contains_private_item(example["expected"])


@pytest.mark.parametrize("text", EXAMPLES["keep"])
def test_the_base_keeps_what_the_module_keeps(text):
    assert clean(text).cleaned == text
    assert not contains_private_item(text)


def test_the_example_file_is_invented_and_has_every_kind():
    assert EXAMPLES["invented"]  # every value shaped like an item is listed as invented
    assert {e["kind"] for e in EXAMPLES["remove"]} >= {"number", "phone", "email", "account", "card"}
    assert MARKER == "[removed]"


def test_the_module_row_keys_are_valid_keys_and_follow_the_formula():
    assert VECTORS
    for v in VECTORS:
        assert re.fullmatch(r"[0-9a-f]{64}", v["hash"])
        text = f"v1|{v['date']}|{v['direction']}|{v['originalCents']}|{v['cleaned']}|{v['ordinal']}"
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == v["hash"]
    rows = [TransactionRow(v["hash"], __import__("datetime").date.fromisoformat(v["date"]), v["direction"], v["originalCents"] // 2, v["cleaned"]) for v in VECTORS]
    # The base accepts the module's keys, directions, dates and cleaned descriptions (checked as of the end of the vectors' last year).
    validate_rows(rows, today=__import__("datetime").date(2028, 1, 1))


def test_the_row_key_does_not_hold_the_share_and_the_wire_row_has_five_fields():
    # The module's wire row (src/transactions/sendClient.ts) is exactly the base's row: no category, percentage or original amount.
    client = (REPO / "apps" / "contentbu" / "private-capture" / "src" / "transactions" / "sendClient.ts").read_text(encoding="utf-8")
    fields = re.search(r"WIRE_FIELDS\s*=\s*\[([^\]]*)\]", client)
    assert fields, "sendClient.ts lists WIRE_FIELDS"
    assert [f.strip().strip('"') for f in fields.group(1).split(",") if f.strip()] == ["date", "direction", "share_cents", "description", "row_key"]
    assert "Category" in CATEGORIES_TS  # the label model still has categories; they are not sent


# ---- the example year and the base's seed file (business-data, task 11.2) ------------------------------------------------------------
# The module's example (one invented year) and the base's seed file for the same business must not drift: the business rows of the first,
# cleaned, are the second, Row_Keys included. The Row_Key formula itself is pinned by the shared vectors above (the module, in
# TypeScript, checks the same vectors, and checks its own keys against this seed file in tests/tx-example.test.ts).

EXAMPLE_JSON = REPO / "apps" / "contentbu" / "private-capture" / "src" / "transactions" / "example" / "example-year.json"
SEED_CSV = REPO / "agentbu" / "industries" / "construction" / "businesses" / "demo-home-repairs" / "transactions.csv"
EXAMPLE_ROWS = json.loads(EXAMPLE_JSON.read_text(encoding="utf-8"))["rows"]
SEED_ROWS = list(csv.DictReader(SEED_CSV.open(encoding="utf-8", newline="")))
GENERIC = {"in": "customer payment", "out": "payment to a person"}
# Marks that must never appear in an example (the contest rules forbid third-party marks). A guard against a slip, not a full list.
REAL_MARKS = (
    "home depot", "lowe's", "lowes", "walmart", "costco", "safeway", "target", "amazon", "netflix", "spotify", "verizon", "at&t", "t-mobile",
    "shell", "chevron", "zelle", "venmo", "paypal", "cash app", "uber", "starbucks", "mcdonald", "ikea", "apple", "google", "square",
    "quickbooks", "intuit", "stripe", "gusto", "adp", "ace hardware", "sherwin", "kaiser", "state farm", "geico", "comcast", "pg&e",
)


def _cents(amount: str) -> int:
    sign = -1 if amount.startswith("-") else 1
    whole, frac = amount.lstrip("-").split(".")
    return sign * (int(whole) * 100 + int(frac))


def _seed_from_example() -> list[dict[str, str]]:
    """The business rows of the example as the module would prepare them: cleaned, a person-to-person row made generic, keys by ordinal."""
    seen: dict[tuple, int] = {}
    out: list[dict[str, str]] = []
    for r in EXAMPLE_ROWS:
        cents = _cents(r["amount"])
        direction = "out" if cents < 0 else "in"
        cleaned = clean(r["description"]).cleaned
        if "FRIENDS AND FAMILY" in r["description"]:
            cleaned = GENERIC[direction]
        ident = (r["date"], direction, cents, cleaned)
        n = seen.get(ident, 0)
        seen[ident] = n + 1
        if r["kind"] == "business":
            digest = hashlib.sha256(f"v1|{r['date']}|{direction}|{cents}|{cleaned}|{n}".encode("utf-8")).hexdigest()
            out.append({"date": r["date"], "amount": r["amount"], "category": r["category"], "description": cleaned, "row_key": digest})
    return out


def test_the_business_rows_of_the_module_example_are_the_base_seed_file_row_keys_included():
    expected = _seed_from_example()
    assert len(expected) == len(SEED_ROWS) > 150
    for want, got in zip(expected, SEED_ROWS, strict=True):
        assert dict(got) == want


def test_the_example_has_three_kinds_and_only_the_business_rows_are_seeded():
    kinds = {r["kind"] for r in EXAMPLE_ROWS}
    assert kinds == {"business", "mixed", "personal"}
    # A mixed row has no share until the owner saves a percentage, so it is never in the seed file.
    seed_keys = {r["row_key"] for r in SEED_ROWS}
    assert len(seed_keys) == len(SEED_ROWS)
    assert len(SEED_ROWS) == sum(1 for r in EXAMPLE_ROWS if r["kind"] == "business")


def test_the_planted_items_are_in_the_example_and_in_no_seed_description():
    raw = "\n".join(r["description"] for r in EXAMPLE_ROWS)
    seed_text = "\n".join(r["description"] for r in SEED_ROWS)
    for planted in ("billing@oakmeadow.example.test", "ACCT 0048213", "4000 1234 5678 9010"):
        assert planted in raw
        assert planted not in seed_text
    assert seed_text.count("[removed]") == 3
    assert not any(contains_private_item(r["description"]) for r in SEED_ROWS)


def test_the_seed_categories_are_the_modules_categories():
    listing = re.search(r"CATEGORIES\s*=\s*\[(.*?)\]\s*as const", CATEGORIES_TS, re.S)
    assert listing
    categories = set(re.findall(r'"([a-z]+)"', listing.group(1)))
    assert {r["category"] for r in SEED_ROWS} <= categories
    assert {r["category"] for r in EXAMPLE_ROWS if r["kind"] == "business"} == {r["category"] for r in SEED_ROWS}


def test_no_real_brand_or_store_name_is_in_the_example_or_the_seed():
    text = (EXAMPLE_JSON.read_text(encoding="utf-8") + SEED_CSV.read_text(encoding="utf-8")).lower()
    # "apple" and "square" are whole words here, so "pineapple" or "squared" would not trip; none of the others is a part of a plain word.
    hits = [m for m in REAL_MARKS if re.search(rf"(?<![a-z]){re.escape(m)}(?![a-z])", text)]
    assert not hits, f"third-party marks in the example data: {hits}"
