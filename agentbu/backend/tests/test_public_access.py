"""Public access: the gates of ``public_router`` and the budget group of public spend."""
from __future__ import annotations

import logging
import secrets
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import delete

from agentbu.api.app import create_app
from agentbu.components.fakes import FakeAppCheckGate
from agentbu.components.nebius import CALL_GROUP, NebiusClient, NebiusDailyLimitError, grouped_purpose
from agentbu.limits import AppLimits
from agentbu.models import PublicRateEvent
from agentbu.plugin import AppContext
from agentbu.testing.nebius_support import MODEL, FakeOpenAI, FakeSink, Verdict, completion, make_settings
from agentbu.tools.public import check_public_settings, client_ip, keyed_hash, public_router

pytestmark = pytest.mark.integration

BUSINESS = uuid4()
GOOD = {"X-Firebase-AppCheck": "valid-app-check-token"}
SECRET_MESSAGE = "my-secret-customer-message-xyz"


class PublicAnswerOut(BaseModel):
    text: str
    mode: str = "demo"
    refused: bool = False


class AskIn(BaseModel):
    message: str


class PublicPlugin:
    name = "public-test"

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        router = public_router()

        @router.get("/echo", response_model=PublicAnswerOut)
        async def echo(business_id: UUID) -> PublicAnswerOut:
            return PublicAnswerOut(text=f"hello from {business_id}")

        @router.get("/group", response_model=PublicAnswerOut)
        async def group(business_id: UUID) -> PublicAnswerOut:
            return PublicAnswerOut(text=str(CALL_GROUP.get()))

        @router.post("/ask", response_model=PublicAnswerOut)
        async def ask(business_id: UUID, body: AskIn) -> PublicAnswerOut:
            return PublicAnswerOut(text="The owner will send you the quote.", refused=True)

        app.include_router(router)

    def lifespan(self, app: FastAPI):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def run():
            yield

        return run()


def make_app(session_factory, *, gate=True, **limits) -> FastAPI:
    defaults = dict(public_business_ids=(BUSINESS,), public_ip_hash_key=secrets.token_hex(8), public_per_ip_per_hour=30, public_per_business_per_hour=300)
    app = create_app(session_factory, plugins=[PublicPlugin()], limits=AppLimits(**{**defaults, **limits}))
    if gate:
        app.state.app_check_gate = FakeAppCheckGate()
    return app


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def url(business=BUSINESS, path="echo") -> str:
    return f"/api/public/businesses/{business}/{path}"


@pytest.fixture(autouse=True)
async def clean_limits(session_factory):
    yield
    async with session_factory() as session:
        await session.execute(delete(PublicRateEvent))
        await session.commit()


async def test_a_declared_business_with_a_valid_app_check_token_is_served(session_factory):
    async with client(make_app(session_factory)) as c:
        response = await c.get(url(), headers=GOOD)
    assert response.status_code == 200
    assert response.json()["text"] == f"hello from {BUSINESS}"
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("business", [str(uuid4()), "not-a-uuid", "00000000-0000-0000-0000-000000000000"])
async def test_an_undeclared_or_malformed_business_is_a_plain_404(session_factory, business):
    async with client(make_app(session_factory)) as c:
        response = await c.get(url(business), headers=GOOD)
    assert response.status_code == 404 and response.json()["code"] == "not_found"


async def test_with_no_key_for_the_limits_the_routes_are_closed(session_factory):
    async with client(make_app(session_factory, public_ip_hash_key="")) as c:
        response = await c.get(url(), headers=GOOD)
    assert response.status_code == 503 and response.json()["code"] == "public_closed"


async def test_with_no_app_check_gate_in_production_the_routes_are_closed(session_factory):
    async with client(make_app(session_factory, gate=False)) as c:
        response = await c.get(url(), headers=GOOD)
    assert response.status_code == 503 and response.json()["code"] == "public_closed"


async def test_app_check_off_serves_without_a_gate(session_factory):
    async with client(make_app(session_factory, gate=False, public_app_check="off")) as c:
        assert (await c.get(url())).status_code == 200


@pytest.mark.parametrize("headers", [{}, {"X-Firebase-AppCheck": "wrong"}, {"X-Firebase-AppCheck": ""}])
async def test_a_missing_or_bad_app_check_token_is_a_401_and_costs_nothing(session_factory, headers):
    app = make_app(session_factory, public_per_ip_per_hour=1)
    async with client(app) as c:
        assert (await c.get(url(), headers=headers)).status_code == 401
        assert (await c.get(url(), headers=headers)).status_code == 401  # the limit of 1 is not used up by refused calls
        assert (await c.get(url(), headers=GOOD)).status_code == 200


async def test_the_per_address_limit_answers_429_with_retry_after_and_ignores_forged_first_hops(session_factory):
    app = make_app(session_factory, public_per_ip_per_hour=2)
    async with client(app) as c:
        real = "9.9.9.9"
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": f"1.1.1.1, {real}"})).status_code == 200
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": f"2.2.2.2, {real}"})).status_code == 200
        blocked = await c.get(url(), headers={**GOOD, "X-Forwarded-For": f"3.3.3.3, {real}"})
        assert blocked.status_code == 429 and blocked.json()["code"] == "rate_limited"
        assert 1 <= int(blocked.headers["retry-after"]) <= 3600
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "8.8.8.8"})).status_code == 200  # another address


async def test_the_per_business_limit_applies_to_every_address(session_factory):
    app = make_app(session_factory, public_per_business_per_hour=3)
    async with client(app) as c:
        for n in range(3):
            assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": f"10.0.0.{n}"})).status_code == 200
        blocked = await c.get(url(), headers={**GOOD, "X-Forwarded-For": "10.0.0.99"})
    assert blocked.status_code == 429


async def test_no_address_is_stored_as_text(session_factory):
    app = make_app(session_factory)
    async with client(app) as c:
        await c.get(url(), headers={**GOOD, "X-Forwarded-For": "203.0.113.77"})
    async with session_factory() as session:
        rows = (await session.execute(PublicRateEvent.__table__.select())).all()
    assert rows and all("203.0.113.77" not in str(tuple(row)) for row in rows)
    assert all(len(row.key_hash) == 64 for row in rows)
    assert {row.scope for row in rows} == {"ip", "business"}


async def test_an_owner_token_makes_no_difference(session_factory):
    token = "cbt_" + "a" * 32 + "_" + "b" * 64
    async with client(make_app(session_factory)) as c:
        plain = await c.get(url(), headers=GOOD)
        with_token = await c.get(url(), headers={**GOOD, "Authorization": f"Bearer {token}"})
        with_junk = await c.get(url(), headers={**GOOD, "Authorization": "Bearer junk"})
    assert plain.status_code == with_token.status_code == with_junk.status_code == 200
    assert plain.json() == with_token.json() == with_junk.json()
    assert token not in with_token.text


async def test_the_budget_group_is_public_for_the_request_and_reset_after(session_factory):
    async with client(make_app(session_factory)) as c:
        response = await c.get(url(path="group"), headers=GOOD)
    assert response.json()["text"] == "public"
    assert CALL_GROUP.get() is None


async def test_a_customer_message_reaches_no_log(session_factory, caplog):
    caplog.set_level(logging.DEBUG)
    async with client(make_app(session_factory)) as c:
        response = await c.post(url(path="ask"), json={"message": SECRET_MESSAGE}, headers=GOOD)
        bad = await c.post(url(path="ask"), json={"wrong": SECRET_MESSAGE}, headers=GOOD)
    assert response.status_code == 200 and bad.status_code == 422
    assert SECRET_MESSAGE not in bad.text  # the validation error does not echo the input either
    logged = "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''}" for r in caplog.records)
    assert SECRET_MESSAGE not in logged and "203.0" not in logged


FORBIDDEN_NAMES = ("token", "secret", "password", "authorization", "hash", "api_key", "apikey", "cookie")


def _field_names(schema: dict, components: dict, seen: set[str]) -> set[str]:
    names: set[str] = set()
    ref = schema.get("$ref")
    if ref:
        key = ref.rsplit("/", 1)[-1]
        if key in seen:
            return names
        seen.add(key)
        return _field_names(components[key], components, seen)
    names |= set(schema.get("properties", {}))
    for sub in schema.get("properties", {}).values():
        names |= _field_names(sub, components, seen)
    for key in ("items", "additionalProperties"):
        if isinstance(schema.get(key), dict):
            names |= _field_names(schema[key], components, seen)
    for key in ("anyOf", "allOf", "oneOf"):
        for sub in schema.get(key, []):
            names |= _field_names(sub, components, seen)
    return names


async def test_no_public_route_has_a_token_like_field_in_a_request_or_a_response(session_factory):
    spec = make_app(session_factory).openapi()
    components = spec.get("components", {}).get("schemas", {})
    public_paths = {p: v for p, v in spec["paths"].items() if p.startswith("/api/public/")}
    assert public_paths
    names: set[str] = set()
    for operations in public_paths.values():
        for operation in operations.values():
            for response in operation.get("responses", {}).values():
                for media in response.get("content", {}).values():
                    names |= _field_names(media.get("schema", {}), components, set())
            for media in operation.get("requestBody", {}).get("content", {}).values():
                names |= _field_names(media.get("schema", {}), components, set())
            names |= {p["name"] for p in operation.get("parameters", [])}
    assert names, "the walk found no field: the test is not looking at anything"
    assert not [n for n in names if any(bad in n.lower() for bad in FORBIDDEN_NAMES)], names


def test_the_limits_never_print_the_secret_key():
    limits = AppLimits(public_ip_hash_key="super-secret-key", judges_code_hashes=("abc",))
    assert "super-secret-key" not in repr(limits) and "abc" not in repr(limits)


def test_the_keyed_hash_depends_on_the_key_and_hides_the_value():
    one, other = keyed_hash("k1", "1.2.3.4"), keyed_hash("k2", "1.2.3.4")
    assert one != other and len(one) == 64 and "1.2.3.4" not in one


def test_the_address_is_the_last_forwarded_hop():
    request = SimpleNamespace(headers={"x-forwarded-for": "6.6.6.6, 7.7.7.7"}, client=SimpleNamespace(host="127.0.0.1"))
    assert client_ip(request) == "7.7.7.7"
    assert client_ip(SimpleNamespace(headers={}, client=SimpleNamespace(host="127.0.0.1"))) == "127.0.0.1"
    assert client_ip(SimpleNamespace(headers={}, client=None)) == "unknown"


def _forwarded(value: str | None, host: str | None = "127.0.0.1", hops: int | None = None):
    headers = {} if value is None else {"x-forwarded-for": value}
    limits = SimpleNamespace() if hops is None else SimpleNamespace(public_trusted_proxy_hops=hops)
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=host) if host else None, app=SimpleNamespace(state=SimpleNamespace(limits=limits)))
def test_the_client_is_the_hop_that_many_places_from_the_end():
    header = "1.1.1.1, 2.2.2.2, 3.3.3.3"
    assert client_ip(_forwarded(header)) == "3.3.3.3"  # the default is the last hop, as before
    assert client_ip(_forwarded(header, hops=1)) == "3.3.3.3"
    assert client_ip(_forwarded(header, hops=2)) == "2.2.2.2"
    assert client_ip(_forwarded(header, hops=3)) == "1.1.1.1"
    assert client_ip(_forwarded(header), trusted_hops=2) == "2.2.2.2"  # an explicit number wins over the setting
def test_with_fewer_hops_than_trusted_the_first_hop_is_the_client():
    assert client_ip(_forwarded("1.1.1.1, 2.2.2.2", hops=5)) == "1.1.1.1"
    assert client_ip(_forwarded("1.1.1.1", hops=2)) == "1.1.1.1"
def test_with_no_hops_the_socket_address_is_the_client_whatever_the_setting():
    assert client_ip(_forwarded(None, hops=2)) == "127.0.0.1"
    assert client_ip(_forwarded("", hops=2)) == "127.0.0.1"
    assert client_ip(_forwarded(None, host=None, hops=2)) == "unknown"
def test_empty_entries_do_not_count_as_hops():
    assert client_ip(_forwarded("1.1.1.1, , 2.2.2.2,", hops=2)) == "1.1.1.1"
def test_the_trusted_hops_setting_defaults_to_one_and_reaches_the_limits(monkeypatch):
    from agentbu.config import Settings
    from agentbu.limits import AppLimits as Limits
    assert AppLimits().public_trusted_proxy_hops == 1
    assert Settings.model_fields["PUBLIC_TRUSTED_PROXY_HOPS"].default == 1
    base = dict(DATABASE_URL="postgresql+asyncpg://u:p@localhost/db", NEBIUS_API_KEY="k")
    assert Limits.from_settings(Settings(_env_file=None, **base)).public_trusted_proxy_hops == 1
    assert Limits.from_settings(Settings(_env_file=None, PUBLIC_TRUSTED_PROXY_HOPS=2, **base)).public_trusted_proxy_hops == 2
    with pytest.raises(ValueError):
        Settings(_env_file=None, PUBLIC_TRUSTED_PROXY_HOPS=0, **base)
async def test_behind_two_hops_each_visitor_has_their_own_limit(session_factory):
    # Firebase Hosting's own server is the last hop (9.9.9.9): with the default every visitor shares one limit, with 2 they do not.
    shared = make_app(session_factory, public_per_ip_per_hour=1)
    async with client(shared) as c:
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "5.5.5.5, 9.9.9.9"})).status_code == 200
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "6.6.6.6, 9.9.9.9"})).status_code == 429
    async with session_factory() as session:
        await session.execute(delete(PublicRateEvent))
        await session.commit()
    own = make_app(session_factory, public_per_ip_per_hour=1, public_trusted_proxy_hops=2)
    async with client(own) as c:
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "5.5.5.5, 9.9.9.9"})).status_code == 200
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "6.6.6.6, 9.9.9.9"})).status_code == 200
        assert (await c.get(url(), headers={**GOOD, "X-Forwarded-For": "5.5.5.5, 9.9.9.9"})).status_code == 429
async def test_the_proxy_shape_is_logged_once_with_names_only(session_factory, caplog):
    from agentbu.tools.public import reset_proxy_shape_event
    reset_proxy_shape_event()
    headers = {**GOOD, "X-Forwarded-For": "5.5.5.5, 9.9.9.9", "Fastly-Client-IP": "7.7.7.7", "X-Fah-Client-Ip": "8.8.8.8"}
    with caplog.at_level(logging.INFO, logger="agentbu.public"):
        async with client(make_app(session_factory)) as c:
            await c.get(url(), headers=headers)
            await c.get(url(), headers=headers)
    events = [r.getMessage() for r in caplog.records if r.name == "agentbu.public"]
    assert events == ["public.proxy_shape forwarded_hops=2 headers_present=fastly-client-ip,x-fah-client-ip,x-forwarded-for"]
    for value in ("5.5.5.5", "9.9.9.9", "7.7.7.7", "8.8.8.8"):
        assert value not in events[0]
async def test_the_proxy_shape_with_no_proxy_headers(session_factory, caplog):
    from agentbu.tools.public import reset_proxy_shape_event
    reset_proxy_shape_event()
    with caplog.at_level(logging.INFO, logger="agentbu.public"):
        async with client(make_app(session_factory)) as c:
            await c.get(url(), headers=GOOD)
    assert [r.getMessage() for r in caplog.records if r.name == "agentbu.public"] == ["public.proxy_shape forwarded_hops=0 headers_present=none"]
def test_app_check_off_is_refused_unless_the_database_is_local():
    local = SimpleNamespace(PUBLIC_APP_CHECK="off", DATABASE_URL="postgresql+asyncpg://u:p@localhost/db")
    remote = SimpleNamespace(PUBLIC_APP_CHECK="off", DATABASE_URL="postgresql+asyncpg://u:p@db.example.com/db")
    required = SimpleNamespace(PUBLIC_APP_CHECK="required", DATABASE_URL="postgresql+asyncpg://u:p@db.example.com/db")
    check_public_settings(local)
    check_public_settings(required)
    with pytest.raises(RuntimeError):
        check_public_settings(remote)


# -- the budget group of public spend --------------------------------------------------------------------------------------


class GroupSink(FakeSink):
    """A sink that knows the day's total and the total of one purpose prefix."""

    def __init__(self, total: Decimal, by_prefix: dict[str, Decimal]):
        super().__init__()
        self.total, self.by_prefix = total, by_prefix

    async def nebius_cost_since(self, since, purpose_prefix=None):
        return self.by_prefix.get(purpose_prefix, Decimal(0)) if purpose_prefix else self.total


async def _call(client: NebiusClient, purpose="classification"):
    return await client.complete(
        messages=[{"role": "user", "content": "x"}], response_schema=Verdict, model_id=MODEL, purpose=purpose, business_id=uuid4()
    )


async def test_public_spend_is_held_to_its_own_cap_below_the_global_one():
    sink = GroupSink(Decimal("0.30"), {"public_": Decimal("0.30")})
    settings = make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal("1"), NEBIUS_PUBLIC_DAILY_COST_CAP_USD=Decimal("0.25"))
    client = NebiusClient(settings, client=FakeOpenAI(completion('{"classification": "ok"}')), log_sink=sink)
    assert (await _call(client)).parsed.classification == "ok"  # outside any group: only the global cap applies
    fake = FakeOpenAI(completion('{"classification": "ok"}'))
    client = NebiusClient(settings, client=fake, log_sink=sink)
    token = CALL_GROUP.set("public")
    try:
        with pytest.raises(NebiusDailyLimitError):
            await _call(client)
    finally:
        CALL_GROUP.reset(token)
    assert fake.calls == []  # nothing was sent


async def test_a_public_call_is_logged_with_the_group_prefix_and_other_calls_are_not():
    sink = GroupSink(Decimal(0), {})
    client = NebiusClient(make_settings(), client=FakeOpenAI(completion('{"classification": "ok"}'), completion('{"classification": "ok"}')), log_sink=sink)
    await _call(client, "generation")
    token = CALL_GROUP.set("public")
    try:
        await _call(client, "generation")
    finally:
        CALL_GROUP.reset(token)
    assert [entry.purpose for _, entry in sink.rows] == ["generation", "public_generation"]
    assert grouped_purpose("public", "public_price_review") == "public_price_review"  # never prefixed twice
    assert grouped_purpose(None, "generation") == "generation"
