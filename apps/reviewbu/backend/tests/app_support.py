"""Helpers for this suite: a profile-like object, made-up reviews, model answers. Nothing here calls a network or the real model."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

REPO = Path(__file__).resolve().parents[4]
BUSINESS_ID: UUID = uuid4()

PUBLIC = {
    "services": ["Leak repairs under sinks", "Gutter cleaning"],
    "hours": ["Monday to Friday, 8 am to 5 pm"],
    "areas": ["Santa Clara", "Sunnyvale"],
}
PUBLIC_PHONE = "(555) 555-0101"
# Private values a reply must never contain (each distinctive, long enough to be scanned for).
PRIVATE = {
    "description": "Owner keeps the spare keys in the blue van zqx",
    "audience": ("Landlords on Elm Street zqx",),
    "topics": ("Insurance claim tricks zqx",),
    "voice_samples": ("We never leave a job half done, zqx friends.",),
    "hard_rules": ("Never mention the cousin who helps zqx",),
    "rule_data": {"license_number": "LIC-778899-zqx"},
}
PRIVATE_TEXTS = (
    PRIVATE["description"],
    PRIVATE["audience"][0],
    PRIVATE["topics"][0],
    PRIVATE["voice_samples"][0],
    PRIVATE["hard_rules"][0],
    "LIC-778899-zqx",
)
SAFE_REPLY_ES = "Gracias por tus palabras. Nos alegra haber ayudado. Puedes llamarnos al (555) 555-0101."
SAFE_REPLY = "Thank you for the kind words. We are glad the sink is fixed. You can reach us at (555) 555-0101."


def profile_object(**overrides: Any) -> SimpleNamespace:
    """A profile-like object for pure tests (the base's tools read attributes only)."""
    base = dict(
        name="Test Home Fixes",
        business_facts={"phone": PUBLIC_PHONE},
        public_info={k: list(v) for k, v in PUBLIC.items()},
        description=PRIVATE["description"],
        audience=list(PRIVATE["audience"]),
        topics=list(PRIVATE["topics"]),
        trusted_sources=[],
        voice_samples=list(PRIVATE["voice_samples"]),
        hard_rules=list(PRIVATE["hard_rules"]),
        rule_data=dict(PRIVATE["rule_data"]),
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def model_reply(reply: str = SAFE_REPLY, language: str = "en") -> dict[str, Any]:
    """What the fake model returns for a draft."""
    return {"language": language, "reply": reply}


# -- an in-memory store with the shape of the base's HandoffRepository, for tests that need no database ---------------------------

import datetime as dt  # noqa: E402
from collections.abc import Mapping  # noqa: E402
from dataclasses import replace  # noqa: E402

from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer  # noqa: E402
from agentbu.repository import NotFoundError  # noqa: E402
from agentbu.tools.handoff import Handoff, InvalidHandoffTransition  # noqa: E402
from reviewbu.components import Components  # noqa: E402

_NEXT = {"open": {"seen", "done"}, "seen": {"done"}, "done": set()}


class MemoryStore:
    """What ``HandoffRepository`` does for one process: business-scoped items, the same status machine, no database."""

    def __init__(self) -> None:
        self.items: dict[UUID, Handoff] = {}
        self.fail_on_create = False

    async def create(self, business_id: UUID, *, app: str, kind: str, summary: str, details: Mapping[str, Any] | None = None) -> Handoff:
        from agentbu.tools.handoff import HandoffStoreError

        if self.fail_on_create:
            raise HandoffStoreError("the hand-off could not be stored")
        now = dt.datetime.now(dt.UTC)
        item = Handoff(uuid4(), business_id, app, kind, "open", summary, dict(details or {}), now, now)
        self.items[item.id] = item
        return item

    async def get(self, business_id: UUID, handoff_id: UUID) -> Handoff:
        item = self.items.get(handoff_id)
        if item is None or item.business_id != business_id:
            raise NotFoundError("hand-off not found")
        return item

    async def list(self, business_id: UUID, *, status: str | None = None, limit: int = 100) -> list[Handoff]:
        rows = [i for i in self.items.values() if i.business_id == business_id and (status is None or i.status == status)]
        return sorted(rows, key=lambda i: i.created_at, reverse=True)[:limit]

    async def set_status(self, business_id: UUID, handoff_id: UUID, status: str) -> Handoff:
        item = await self.get(business_id, handoff_id)
        if status not in _NEXT[item.status]:
            raise InvalidHandoffTransition(item.status, status)
        self.items[item.id] = replace(item, status=status)
        return self.items[item.id]

    async def delete(self, business_id: UUID, handoff_id: UUID) -> None:
        await self.get(business_id, handoff_id)
        del self.items[handoff_id]

    def age(self, handoff_id: UUID, delta: dt.timedelta) -> None:
        """Make an item older by ``delta`` (for the retention tests)."""
        item = self.items[handoff_id]
        self.items[handoff_id] = replace(item, created_at=item.created_at - delta)


def components(client: Any | None = None, reviewer: Any | None = None) -> Components:
    return Components(client=client or FakeNebiusClient(default=model_reply()), reviewer=reviewer or FakePriceReviewer(), model_id="fake/model")


class Harness:
    """The service's callables with fakes: the store, the components, a slot counter that can be made to refuse."""

    def __init__(self, client: Any | None = None, reviewer: Any | None = None, **limit_overrides: Any) -> None:
        from reviewbu.limits import ReviewBuLimits

        self.store = MemoryStore()
        self.pieces = components(client, reviewer)
        self.limits = ReviewBuLimits(**limit_overrides)
        self.slots = 0
        self.slot_error: Exception | None = None
        self.components_calls = 0

    async def get_components(self) -> Components:
        self.components_calls += 1
        return self.pieces

    async def take_slot(self) -> None:
        if self.slot_error is not None:
            raise self.slot_error
        self.slots += 1
