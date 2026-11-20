"""The model pieces of a live turn: the client, the price reviewer of ``guard_answer`` and the model id.

Built **only** in live mode, so a demo request never constructs a client. The default factory builds the base's ``NebiusClient``
with the repository as its log sink: without a sink the client enforces no daily cap. Tests and the local dev server put another
factory on ``app.state.supportbu_components`` (the fakes of ``agentbu.components.fakes``).
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agentbu.components.nebius import NebiusClient
from agentbu.config import get_settings
from agentbu.repository import MemoryRepository
from agentbu.tools.guard import NebiusPriceReviewer, PriceReviewer


@dataclass(frozen=True)
class Components:
    client: Any  # NebiusClient or a fake with the same ``complete``
    reviewer: PriceReviewer
    model_id: str


ComponentFactory = Callable[[MemoryRepository, UUID], Awaitable[Components]]


async def nebius_components(repo: MemoryRepository, business_id: UUID) -> Components:
    settings = get_settings()
    client = NebiusClient(settings, log_sink=repo)
    return Components(client=client, reviewer=NebiusPriceReviewer(client, settings), model_id=settings.NEBIUS_FAST_MODEL)


__all__ = ["ComponentFactory", "Components", "nebius_components"]
