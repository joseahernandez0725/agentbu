"""Log redaction, the access log and property C8 (capture spec task 5). Fakes only."""

from __future__ import annotations

import logging
from uuid import uuid4

import httpx
import pytest
from api_env import Env
from capture_support import bearer
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from route_registry import OPEN_GETS, PROTECTED
from sqlalchemy import text

from contentbu.api.app import create_app
from contentbu.limits import ContentBuLimits
from agentbu.auth.tokens import TOKEN_RE, TokenRepository, build_token, parse_token
from agentbu.logging_redaction import (
    ACCESS_LOGGER,
    PLACEHOLDER,
    AccessLog,
    RedactionFilter,
    install_log_redaction,
    redact,
)
from agentbu.models import Base, NebiusCallLog
from agentbu.token import build_parser, run

install_log_redaction()

tokens = st.builds(
    lambda i, s: f"cbt_{i}_{s}",
    st.from_regex(r"[0-9a-f]{32}", fullmatch=True),
    st.from_regex(r"[0-9a-f]{64}", fullmatch=True),
)
junk = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=40)


# -- redact ---------------------------------------------------------------------------------


@settings(max_examples=200, deadline=None)
@given(token=tokens, before=junk, after=junk)
def test_redact_removes_every_token_shaped_string(token, before, after):
    out = redact(f"{before} {token} {after} and again {token}")
    assert token not in out and not TOKEN_RE.search(out.replace(" ", "\n")) and PLACEHOLDER in out
    assert redact(out) == out  # idempotent


def test_mcp_path_segments_are_redacted_even_when_malformed():
    assert redact("POST /mcp/whatever-this-is 200") == f"POST /mcp/{PLACEHOLDER} 200"
    assert redact("/mcp") == "/mcp" and redact("/api/businesses/x") == "/api/businesses/x"
    good = build_token(uuid4(), "ab" * 32)
    assert redact(f"/mcp/{good}") == f"/mcp/{PLACEHOLDER}"


def test_records_are_redacted_at_creation_in_message_args_and_exceptions(caplog):
    token = build_token(uuid4(), "cd" * 32)
    logger = logging.getLogger("some.library")
    with caplog.at_level(logging.DEBUG):
        logger.info("GET /mcp/%s", token)
        logger.warning("token=%s", token, extra={"x": 1})
        logger.info("dict %(t)s", {"t": token})
        try:
            raise ValueError(f"bad path /mcp/{token}")
        except ValueError:
            logger.exception("failed")
    assert token not in caplog.text and PLACEHOLDER in caplog.text
    for record in caplog.records:
        assert token not in record.getMessage() and token not in (record.exc_text or "")


def test_the_filter_redacts_a_record_it_is_given():
    token = build_token(uuid4(), "ef" * 32)
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "path /mcp/%s", (token,), None)
    assert RedactionFilter().filter(record) is True
    assert token not in record.getMessage()


# -- the access log ----------------------------------------------------------------------------


async def test_access_log_has_method_redacted_path_status_and_duration_only(caplog):
    token = build_token(uuid4(), "12" * 32)

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 418, "headers": []})
        await send({"type": "http.response.body", "body": b"BODYSECRET"})

    app = AccessLog(inner)
    with caplog.at_level(logging.INFO, logger=ACCESS_LOGGER):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            await client.post(f"/mcp/{token}?q=QUERYSECRET", content=b"BODYSECRET", headers={"Authorization": "Bearer HEADERSECRET"})
            await client.get("/api/businesses/abc")
    lines = [r.getMessage() for r in caplog.records if r.name == ACCESS_LOGGER]
    assert len(lines) == 2
    assert lines[0].startswith(f"POST /mcp/{PLACEHOLDER} 418 ") and lines[0].endswith("ms")
    assert lines[1].startswith("GET /api/businesses/abc 418 ")
    joined = " ".join(lines)
    for secret in (token, "QUERYSECRET", "BODYSECRET", "HEADERSECRET"):
        assert secret not in joined


def test_the_nebius_call_log_stores_no_text_columns_for_content_or_tokens():
    columns = {c.name for c in NebiusCallLog.__table__.columns}
    assert columns == {
        "id", "business_id", "model_id", "input_tokens", "output_tokens",
        "estimated_cost", "latency_ms", "purpose", "created_at",
    }


# -- property C8 -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


def _specs():
    return [("protected", i) for i in range(len(PROTECTED))] + [("open", i) for i in range(len(OPEN_GETS))] + [("mcp", 0)]


@st.composite
def _call(draw):
    kind, index = draw(st.sampled_from(_specs()))
    label = draw(st.sampled_from(["pwa", "mcp", "extension", "bad"]))
    where = draw(st.sampled_from(["bearer", "bearer", "query", "path"]))
    return kind, index, label, where, draw(st.integers(0, 10_000))


async def _dump_database(session_factory) -> str:
    """Every row of every table as text, so a stored token value cannot hide in a column."""
    parts: list[str] = []
    async with session_factory() as s:
        for table in Base.metadata.sorted_tables:
            rows = await s.execute(text(f'SELECT t::text FROM "{table.name}" t'))
            parts.extend(r[0] for r in rows)
    return "\n".join(parts)


# Feature: capture, Property C8: Secret hygiene
# Validates: Requirements 7.2, 7.15, 10.2
@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(calls=st.lists(_call(), min_size=1, max_size=6))
async def test_c8_a_token_value_appears_nowhere(env, session_factory, caplog, capsys, calls):
    caplog.clear()
    values = [*env.tokens.values(), env.b_pwa, env.revoked]
    outputs: list[str] = []
    saw_mcp_path = False
    # A fresh app per example with its lifespan running, so a valid /mcp/<token> call really
    # reaches the MCP SDK (its session manager can only be started once per app).
    app = create_app(
        session_factory, component_factory=env.fakes.factory, limits=ContentBuLimits(mcp_allowed_hosts=("t",))
    )
    with caplog.at_level(logging.DEBUG):
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as client:
            for kind, index, label, where, n in calls:
                token = {
                    "pwa": env.tokens["pwa"], "mcp": env.tokens["mcp"],
                    "extension": env.tokens["extension"], "bad": f"cbt_{'0' * 32}_{'1' * 64}",
                }[label]
                headers = bearer(token) if where == "bearer" else {}
                ids = {k: str(v) for k, v in env.ids.items()}
                if kind == "mcp":
                    url = f"/mcp/{token}" if where in ("path", "query") else "/mcp"
                    res = await client.post(
                        url, json={"jsonrpc": "2.0", "id": n, "method": "tools/list"},
                        headers={**headers, "Accept": "application/json, text/event-stream"},
                    )
                    saw_mcp_path = saw_mcp_path or where in ("path", "query")
                elif kind == "open":
                    url = OPEN_GETS[index].format(**ids) + (f"?token={token}" if where == "query" else "")
                    res = await client.get(url, headers=headers)
                else:
                    spec = PROTECTED[index]
                    # Keep the writes harmless: the profile and capture routes are idempotent enough.
                    url = spec.url(ids) + (f"?token={token}" if where == "query" else "")
                    res = await client.request(spec.method, url, headers=headers, **spec.request_kwargs())
                outputs.append(res.text + "\n" + "\n".join(f"{k}: {v}" for k, v in res.headers.items()))

    logs = caplog.text + "\n".join(r.getMessage() + (r.exc_text or "") for r in caplog.records)
    for value in values:
        assert value not in logs, "token in a log record"
        assert not any(value in out for out in outputs), "token in a response"
    assert "/mcp/cbt_" not in logs
    if saw_mcp_path:
        assert f"/mcp/{PLACEHOLDER}" in logs


async def test_c8_token_list_output_and_the_database_hold_no_raw_token(env, session_factory, capsys):
    await run(build_parser().parse_args(["list", "--business", str(env.a)]), session_factory)
    listing = capsys.readouterr().out
    dump = await _dump_database(session_factory)
    async with session_factory() as s:
        hashes = [
            r[0] for r in await s.execute(text("SELECT token_hash FROM api_tokens WHERE business_id = :b"), {"b": env.a})
        ]
    assert hashes
    for value in [*env.tokens.values(), env.b_pwa, env.revoked]:
        parsed = parse_token(value)
        assert value not in listing and value not in dump  # the raw token is stored nowhere
        assert parsed.secret not in listing and parsed.secret not in dump  # nor its secret part
    for h in hashes:
        assert h not in listing  # list never shows the hash
    assert "revoked" in listing and "active" in listing


# -- D2: the production entry point (deployment spec) ---------------------------------------------------------------

path_segments = st.from_regex(r"[A-Za-z0-9_\-]{8,40}", fullmatch=True)


# Feature: deployment, Property D2: no secret reaches the app's logs
# Validates: Requirements 6.6, 6.8
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(calls=st.lists(st.tuples(tokens, path_segments), min_size=1, max_size=3))
async def test_d2_the_production_entry_point_writes_no_secret_to_the_log(engine, caplog, capsys, calls):
    """``create_default_app`` is what the container runs. Only the engine is the test one; everything else is the real path."""
    from agentbu.api import app as app_module
    from agentbu.config import get_settings
    from contentbu.config import get_contentbu_settings

    caplog.clear()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", "postgresql+asyncpg://unused/unused")  # never connected: the engine below replaces it
        mp.setenv("NEBIUS_API_KEY", "not-a-real-key")
        mp.setenv("MCP_ALLOWED_HOSTS", "t")
        mp.setattr(app_module, "create_async_engine", lambda url, **kwargs: engine)
        get_settings.cache_clear()
        get_contentbu_settings.cache_clear()
        try:
            app = app_module.create_default_app()
        finally:
            get_settings.cache_clear()
            get_contentbu_settings.cache_clear()

    assert logging.getLogger("uvicorn.access").disabled  # the container also starts uvicorn with --no-access-log
    secrets: list[str] = []
    with caplog.at_level(logging.DEBUG):
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as client:
            for token, segment in calls:
                secrets += [token, segment]
                await client.post(f"/mcp/{token}", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                await client.get(f"/mcp/{segment}")
                await client.get("/api/me", headers=bearer(token))
                await client.get(f"/api/me?token={token}")

    captured = capsys.readouterr()
    output = "\n".join([caplog.text, captured.out, captured.err])
    output += "\n".join(r.getMessage() + (r.exc_text or "") for r in caplog.records)
    for secret in secrets:
        assert secret not in output
    assert f"/mcp/{PLACEHOLDER}" in output  # the production access log ran and redacted the path
