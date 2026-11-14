"""Tokens and the token CLI (capture spec tasks 3.1 and 3.2). Real test Postgres, no network."""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from capture_support import temp_business
from sqlalchemy import select

from contentbu.auth.tokens import (
    TOKEN_RE,
    TokenRepository,
    UnknownLabelError,
    build_token,
    hash_secret,
    parse_token,
)
from contentbu.models import ApiToken
from contentbu.token import build_parser, run


# -- pure format ------------------------------------------------------------------


def test_parse_round_trip_and_format():
    tid = uuid4()
    secret = "ab" * 32
    token = build_token(tid, secret)
    assert TOKEN_RE.fullmatch(token) and token.startswith("cbt_")
    parsed = parse_token(token)
    assert (parsed.token_id, parsed.secret) == (tid, secret)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "cbt_",
        "cbt_x_y",
        "bearer",
        f"cbt_{uuid4().hex}",
        f"cbt_{uuid4().hex}_{'a' * 63}",
        f"cbt_{uuid4().hex}_{'a' * 65}",
        f"cbt_{uuid4().hex}_{'g' * 64}",
        f"cbt_{uuid4().hex.upper()}_{'a' * 64}",
        f"xbt_{uuid4().hex}_{'a' * 64}",
        f" cbt_{uuid4().hex}_{'a' * 64}",
        f"cbt_{uuid4().hex}_{'a' * 64}\n",
        f"cbt_{uuid4().hex}_{'a' * 64}/x",
        123,
    ],
)
def test_every_malformed_token_parses_to_none(raw):
    assert parse_token(raw) is None


def test_hash_is_not_the_secret():
    secret = "cd" * 32
    assert hash_secret(secret) != secret and secret not in hash_secret(secret)
    assert len(hash_secret(secret)) == 64


# -- repository -------------------------------------------------------------------------


@pytest.mark.integration
async def test_issue_verify_revoke(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        tokens = TokenRepository(session)
        issued = await tokens.issue(bid, "pwa")
        assert "secret" not in repr(issued) and issued.token not in repr(issued)

        ctx = await tokens.verify(issued.token)
        assert (ctx.token_id, ctx.business_id, ctx.label) == (issued.token_id, bid, "pwa")

        # Only a hash is stored.
        row = await tokens.get_by_id(issued.token_id)
        secret = parse_token(issued.token).secret
        assert row.token_hash == hash_secret(secret)
        assert secret not in row.token_hash and issued.token not in row.token_hash

        assert await tokens.revoke(issued.token_id) is True
        assert await tokens.revoke(issued.token_id) is True  # idempotent
        assert await tokens.verify(issued.token) is None  # a revoked token never verifies again
        assert await tokens.revoke(uuid4()) is False


@pytest.mark.integration
async def test_wrong_secret_unknown_id_and_junk_all_fail_alike(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        tokens = TokenRepository(session)
        issued = await tokens.issue(bid, "mcp")
        parsed = parse_token(issued.token)
        wrong_secret = build_token(parsed.token_id, "0" * 64)
        unknown = build_token(uuid4(), parsed.secret)
        for bad in (wrong_secret, unknown, "junk", "", None):
            assert await tokens.verify(bad) is None
        assert await tokens.verify(issued.token) is not None


@pytest.mark.integration
async def test_unknown_label_is_refused_and_each_label_is_independent(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        tokens = TokenRepository(session)
        with pytest.raises(UnknownLabelError):
            await tokens.issue(bid, "admin")
        a, b = await tokens.issue(bid, "extension"), await tokens.issue(bid, "extension")
        assert a.token != b.token
        await tokens.revoke(a.token_id)
        assert await tokens.verify(a.token) is None
        assert await tokens.verify(b.token) is not None  # revoking one leaves the other


@pytest.mark.integration
async def test_list_has_no_hash_and_touch_is_at_most_once_a_minute(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        tokens = TokenRepository(session)
        issued = await tokens.issue(bid, "pwa")
        (info,) = await tokens.list_for_business(bid)
        assert not hasattr(info, "token_hash") and info.status == "active"
        assert info.last_used_at is None

        t0 = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
        await tokens.touch_last_used(issued.token_id, t0)
        await tokens.touch_last_used(issued.token_id, t0 + dt.timedelta(seconds=30))
        assert (await tokens.list_for_business(bid))[0].last_used_at == t0
        await tokens.touch_last_used(issued.token_id, t0 + dt.timedelta(seconds=61))
        assert (await tokens.list_for_business(bid))[0].last_used_at == t0 + dt.timedelta(seconds=61)


@pytest.mark.integration
async def test_tokens_of_another_business_are_not_listed(session_factory):
    async with temp_business(session_factory, "A Co") as (_, session, a):
        async with temp_business(session_factory, "B Co") as (_, _, b):
            await TokenRepository(session).issue(a, "pwa")
            assert await TokenRepository(session).list_for_business(b) == []


# -- CLI ----------------------------------------------------------------------------------


def _args(*argv):
    return build_parser().parse_args(list(argv))


@pytest.mark.integration
async def test_cli_issue_list_revoke(session_factory, capsys):
    async with temp_business(session_factory) as (_, session, bid):
        assert await run(_args("issue", "--business", str(bid), "--label", "mcp"), session_factory) == 0
        out = capsys.readouterr()
        token = out.out.strip()
        assert TOKEN_RE.fullmatch(token)
        assert "shown only once" in out.err and token not in out.err

        assert await run(_args("issue", "--business", str(bid), "--label", "extension"), session_factory) == 0
        other = capsys.readouterr().out.strip()

        assert await run(_args("list", "--business", str(bid)), session_factory) == 0
        listing = capsys.readouterr().out
        parsed = parse_token(token)
        row_hash = (await session.scalar(select(ApiToken.token_hash).where(ApiToken.id == parsed.token_id)))
        assert token not in listing and other not in listing
        assert parsed.secret not in listing and row_hash not in listing
        assert "mcp" in listing and "extension" in listing and "active" in listing and "never" in listing

        assert await run(_args("revoke", "--token-id", str(parsed.token_id)), session_factory) == 0
        capsys.readouterr()
        tokens = TokenRepository(session)
        assert await tokens.verify(token) is None
        assert await tokens.verify(other) is not None  # the other token is unaffected

        await run(_args("list", "--business", str(bid)), session_factory)
        statuses = capsys.readouterr().out
        assert "revoked" in statuses and "active" in statuses


@pytest.mark.integration
async def test_cli_errors_exit_non_zero_with_a_plain_message(session_factory, capsys):
    assert await run(_args("issue", "--business", str(uuid4()), "--label", "pwa"), session_factory) == 1
    assert "no such business" in capsys.readouterr().err
    assert await run(_args("revoke", "--token-id", str(uuid4())), session_factory) == 1
    assert "no such token" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        _args("issue", "--business", str(uuid4()), "--label", "admin")
    with pytest.raises(SystemExit):
        _args("revoke", "--token-id", "not-a-uuid")
