"""The invented quote requests of the tokenless owner view (the demo button on the owner page).

Fixed constants, written here and nowhere else: invented names, `555-01xx` phone numbers, `@example.com` emails, no brands. Two are
written in English and two in Spanish, shown as the customer "wrote" them (not translated), like the owner's view with its language
field. Nothing in this module reads the database, a hand-off or a model: the module imports no repository and no session.

Only the ``created_at`` values move: they are offsets from "now", so the examples never look stale.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from uuid import UUID

from supportbu.schemas import OwnerRequestOut


@dataclass(frozen=True)
class _Example:
    id: UUID
    status: str
    hours_ago: float
    language: str
    job: str
    area: str
    when: str
    name: str
    phone: str | None
    email: str | None
    incomplete: bool = False

    @property
    def summary(self) -> str:
        return f"{self.job}, {self.area}, {self.when}"


EXAMPLES: tuple[_Example, ...] = (
    _Example(UUID("d0d0d0d0-0000-4000-8000-000000000001"), "open", 2, "en", "Replace a dripping kitchen faucet",
             "Maple Grove", "This Saturday morning", "Dana Brightwater", "(555) 555-0142", "dana.b@example.com"),
    _Example(UUID("d0d0d0d0-0000-4000-8000-000000000002"), "seen", 20, "en", "Patch and repaint a hallway wall",
             "Cedar Heights", "Sometime next week", "Theo Marlowe", None, "theo.m@example.com", incomplete=True),
    _Example(UUID("d0d0d0d0-0000-4000-8000-000000000003"), "open", 5, "es", "Arreglar una puerta de clóset que no cierra",
             "Valle Verde", "El lunes por la tarde", "Marisol Quintero", "(555) 555-0177", None),
    _Example(UUID("d0d0d0d0-0000-4000-8000-000000000004"), "done", 70, "es", "Cambiar dos enchufes en la cocina",
             "Lomas del Sol", "Ya se hizo la visita", "Ernesto Valdivia", "(555) 555-0163", "ernesto.v@example.com"),
)
EXAMPLE_IDS = frozenset(e.id for e in EXAMPLES)


def demo_requests(now: dt.datetime | None = None) -> list[OwnerRequestOut]:
    """The four invented requests, newest first, in the same shape as the owner's real list. Always ``demo: true``."""
    moment = now or dt.datetime.now(dt.UTC)
    items = [
        OwnerRequestOut(
            id=e.id, status=e.status,  # type: ignore[arg-type]
            summary=e.summary, created_at=moment - dt.timedelta(hours=e.hours_ago),
            job=e.job, area=e.area, when=e.when, name=e.name, phone=e.phone, email=e.email,
            language=e.language,  # type: ignore[arg-type]
            demo=True, incomplete=e.incomplete,
        )
        for e in EXAMPLES
    ]
    return sorted(items, key=lambda r: r.created_at, reverse=True)


__all__ = ["EXAMPLES", "EXAMPLE_IDS", "demo_requests"]
