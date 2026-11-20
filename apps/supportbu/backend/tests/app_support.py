"""Helpers for this suite: the app on the base with fakes, a made-up business, model turns, cleanup.

Nothing here calls a network or the model: the client is ``FakeNebiusClient`` and the App Check gate is ``FakeAppCheckGate``.
"""
from __future__ import annotations

import hashlib
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import delete

from agentbu.api.app import create_app
from agentbu.components.fakes import FakeAppCheckGate, FakeNebiusClient, FakePriceReviewer
from agentbu.models import Business, NebiusCallLog, PublicRateEvent
from agentbu.repository import BusinessProfileInput, MemoryRepository
from supportbu.components import Components
from supportbu.limits import SupportBuLimits
from supportbu.plugin import SupportbuPlugin

REPO = Path(__file__).resolve().parents[4]
GOOD = {"X-Firebase-AppCheck": "valid-app-check-token"}
JUDGES_CODE = "a-judges-code-for-tests-only"
LIVE = {**GOOD, "X-Judges-Code": JUDGES_CODE}
HASH_KEY = "test-hash-key-0123456789"

PUBLIC = {
    "services": ["Leak repairs under sinks", "Gutter cleaning"],
    "hours": ["Monday to Friday, 8 am to 5 pm"],
    "areas": ["Santa Clara", "Sunnyvale"],
}
# Private values a reply must never contain (each distinctive, long enough to be scanned for).
PRIVATE = {
    "description": "Owner keeps the spare keys in the blue van zqx",
    "audience": ("Landlords on Elm Street zqx",),
    "topics": ("Insurance claim tricks zqx",),
    "hard_rules": ("Never mention the cousin who helps zqx",),
    "rule_data": {"license_number": "LIC-778899-zqx"},
}


def profile_object(**overrides: Any) -> SimpleNamespace:
    """A profile-like object for pure tests (the base's tools read attributes only)."""
    base = dict(
        name="Test Home Fixes",
        business_facts={"phone": "(555) 555-0101"},
        public_info={k: list(v) for k, v in PUBLIC.items()},
        description=PRIVATE["description"],
        audience=list(PRIVATE["audience"]),
        topics=list(PRIVATE["topics"]),
        trusted_sources=[],
        voice_samples=[],
        hard_rules=list(PRIVATE["hard_rules"]),
        rule_data=dict(PRIVATE["rule_data"]),
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def model_turn(reply: str = "Hello.", *, intent: str = "smalltalk", facts_used: tuple[str, ...] = (), language: str = "en",
               **fields: str | None) -> dict[str, Any]:
    names = ("job", "area", "when", "name", "phone", "email")
    return {
        "language": language,
        "intent": intent,
        "reply": reply,
        "facts_used": list(facts_used),
        "fields": {n: fields.get(n) for n in names},
    }


def fake_components(client: Any, reviewer: Any | None = None):
    async def factory(repo, business_id):
        return Components(client=client, reviewer=reviewer or FakePriceReviewer(), model_id="fake/model")

    return factory


def judges_hashes() -> tuple[str, ...]:
    return (hashlib.sha256(JUDGES_CODE.encode()).hexdigest(),)


def make_app(session_factory, business_ids, *, client: Any | None = None, reviewer: Any | None = None, components=None,
             **limit_overrides: Any) -> FastAPI:
    limits = dict(
        public_business_ids=tuple(business_ids),
        public_ip_hash_key=HASH_KEY,
        public_per_ip_per_hour=10_000,
        public_per_business_per_hour=10_000,
        judges_code_hashes=judges_hashes(),
        judges_guesses_per_hour=10_000,
    )
    limits.update(limit_overrides)
    factory = components or fake_components(client or FakeNebiusClient(default=model_turn()), reviewer)
    app = create_app(session_factory, plugins=[SupportbuPlugin(factory)], limits=SupportBuLimits(**limits))
    app.state.app_check_gate = FakeAppCheckGate()
    return app


def http(app: FastAPI, address: str = "203.0.113.7") -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(address, 5000)), base_url="http://test")


def info_url(business_id: UUID) -> str:
    return f"/api/public/businesses/{business_id}/supportbu"


def conversation_url(business_id: UUID) -> str:
    return f"/api/public/businesses/{business_id}/supportbu/conversation"


def owner_url(business_id: UUID, rest: str = "") -> str:
    return f"/api/supportbu/businesses/{business_id}/requests{rest}"


async def new_business(session_factory, *, name: str = "Test Home Fixes", public: dict | None = None,
                       facts: dict | None = None, private: bool = True) -> UUID:
    async with session_factory() as session:
        extra = dict(PRIVATE) if private else {}
        business, _, _ = await MemoryRepository(session).upsert_business_profile(
            "acme",
            BusinessProfileInput(
                name=name,
                description=extra.get("description"),
                audience=tuple(extra.get("audience", ())),
                topics=tuple(extra.get("topics", ())),
                hard_rules=tuple(extra.get("hard_rules", ())),
                rule_data=dict(extra.get("rule_data", {})),
                business_facts=facts if facts is not None else {"phone": "(555) 555-0101"},
                public_info=public if public is not None else PUBLIC,
            ),
        )
        return business.id


async def remove(session_factory, *business_ids: UUID) -> None:
    async with session_factory() as session:
        await session.execute(delete(NebiusCallLog).where(NebiusCallLog.business_id.in_(business_ids)))
        await session.execute(delete(Business).where(Business.id.in_(business_ids)))  # hand-offs cascade
        await session.execute(delete(PublicRateEvent))
        await session.commit()


@asynccontextmanager
async def business(session_factory, **kw):
    bid = await new_business(session_factory, name=kw.pop("name", f"Test Home Fixes {uuid4().hex[:8]}"), **kw)
    try:
        yield bid
    finally:
        await remove(session_factory, bid)


def customer(*texts: str) -> list[dict[str, str]]:
    return [{"role": "customer", "text": t} for t in texts]


def alternating(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    """[(role, text), ...] as turns."""
    return [{"role": role, "text": text} for role, text in pairs]
