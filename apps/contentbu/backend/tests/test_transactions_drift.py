"""Drift tests between the private-capture module (this app's) and the base's transaction code (business-data, task 8).

The module cleans a bank description on the owner's computer; the base repeats the rule on receipt (``agentbu.privacy``). Both are held to
one file of invented examples, and the Row_Keys of the module are valid keys for the base. Only this suite can read both sides: the base
names no app and the module imports nothing of the base.
"""
from __future__ import annotations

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
