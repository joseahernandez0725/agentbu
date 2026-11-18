"""The owner hand-off: business isolation, the status machine, and nothing about a customer in a log, an error or a repr."""
from __future__ import annotations

import ast
import logging
from pathlib import Path
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import delete

from agentbu.models import Business
from agentbu.repository import NotFoundError
from agentbu.tools import handoff as handoff_module
from agentbu.tools.handoff import Handoff, HandoffRepository, HandoffStoreError, InvalidHandoffTransition

pytestmark = pytest.mark.integration

_text = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), min_size=1, max_size=40)
_summary = _text.filter(lambda s: bool(s.strip()))  # a hand-off needs a summary with something in it


async def _two_businesses(session_factory):
    async with session_factory() as setup:
        a, b = Business(style_pack="acme"), Business(style_pack="acme")
        setup.add_all([a, b])
        await setup.commit()
        return a.id, b.id


async def _remove(session_factory, *ids):
    async with session_factory() as cleanup:
        await cleanup.execute(delete(Business).where(Business.id.in_(ids)))  # hand-offs cascade
        await cleanup.commit()


# Feature: lean-base, Property 6: hand-offs are isolated
@settings(max_examples=40, deadline=None)
@given(items_a=st.lists(st.tuples(_summary, _text), max_size=4), items_b=st.lists(st.tuples(_summary, _text), max_size=4))
async def test_nothing_created_for_one_business_is_visible_to_another(session_factory, items_a, items_b):
    a_id, b_id = await _two_businesses(session_factory)
    try:
        async with session_factory() as session:
            repo = HandoffRepository(session)
            made_a = {(await repo.create(a_id, app="x", kind="quote", summary=s, details={"m": d})).id for s, d in items_a}
            made_b = {(await repo.create(b_id, app="x", kind="quote", summary=s, details={"m": d})).id for s, d in items_b}
            assert {h.id for h in await repo.list(a_id)} == made_a
            assert {h.id for h in await repo.list(b_id)} == made_b
            for foreign in made_b:
                with pytest.raises(NotFoundError):
                    await repo.get(a_id, foreign)
                with pytest.raises(NotFoundError):
                    await repo.set_status(a_id, foreign, "seen")
                with pytest.raises(NotFoundError):
                    await repo.delete(a_id, foreign)
            assert {h.id for h in await repo.list(b_id)} == made_b  # nothing changed by the attempts
    finally:
        await _remove(session_factory, a_id, b_id)


async def test_the_status_machine_moves_forward_only(session_factory):
    a_id, _ = await _two_businesses(session_factory)
    try:
        async with session_factory() as session:
            repo = HandoffRepository(session)
            item = await repo.create(a_id, app="x", kind="quote_request", summary="Call back Ana", details={"phone": "415"})
            assert item.status == "open"
            assert (await repo.set_status(a_id, item.id, "seen")).status == "seen"
            with pytest.raises(InvalidHandoffTransition):
                await repo.set_status(a_id, item.id, "open")
            assert (await repo.set_status(a_id, item.id, "done")).status == "done"
            with pytest.raises(InvalidHandoffTransition):
                await repo.set_status(a_id, item.id, "seen")
            shortcut = await repo.create(a_id, app="x", kind="quote_request", summary="Call back Bo")
            assert (await repo.set_status(a_id, shortcut.id, "done")).status == "done"
            assert [h.status for h in await repo.list(a_id, status="done")] == ["done", "done"]
            assert await repo.list(a_id, status="open") == []
            await repo.delete(a_id, item.id)
            with pytest.raises(NotFoundError):
                await repo.get(a_id, item.id)
    finally:
        await _remove(session_factory, a_id)


async def test_an_unknown_business_and_bad_input_are_refused(session_factory):
    async with session_factory() as session:
        repo = HandoffRepository(session)
        with pytest.raises(NotFoundError):
            await repo.create(uuid4(), app="x", kind="quote", summary="s")
        a_id, _ = await _two_businesses(session_factory)
        try:
            with pytest.raises(ValueError):
                await repo.create(a_id, app="x", kind="quote", summary="   ")
            with pytest.raises(ValueError):
                await repo.list(a_id, status="deleted")
        finally:
            await _remove(session_factory, a_id)


CUSTOMER_SECRET = "Ana-Lopez-415-SECRET-needle"


async def test_a_customer_string_is_in_no_log_no_error_and_no_repr(session_factory, caplog):
    a_id, _ = await _two_businesses(session_factory)
    caplog.set_level(logging.DEBUG)
    try:
        async with session_factory() as session:
            repo = HandoffRepository(session)
            item = await repo.create(a_id, app="x", kind="quote_request", summary=f"Call {CUSTOMER_SECRET}", details={"name": CUSTOMER_SECRET})
            assert CUSTOMER_SECRET not in repr(item) and CUSTOMER_SECRET not in str(item)
            assert isinstance(item, Handoff) and item.details["name"] == CUSTOMER_SECRET  # the owner can still read it
            await repo.set_status(a_id, item.id, "seen")

            # Fail on purpose: a NUL character cannot be stored in JSONB, and the driver's own error prints its parameters.
            with pytest.raises(HandoffStoreError) as failure:
                await repo.create(a_id, app="x", kind="quote_request", summary=CUSTOMER_SECRET, details={"name": CUSTOMER_SECRET + "\x00"})
            assert CUSTOMER_SECRET not in str(failure.value) and CUSTOMER_SECRET not in repr(failure.value)
            assert failure.value.__cause__ is None and failure.value.__suppress_context__
    finally:
        await _remove(session_factory, a_id)
    logged = "\n".join(f"{r.getMessage()} {r.exc_text or ''}" for r in caplog.records)
    assert CUSTOMER_SECRET not in logged


def test_the_module_never_logs_or_prints():
    tree = ast.parse(Path(handoff_module.__file__).read_text(encoding="utf-8"))
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "logging" not in imported and "structlog" not in imported
    assert not {"print", "getLogger"} & called
