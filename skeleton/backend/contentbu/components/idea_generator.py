"""Nebius-backed ``IdeaGenerator`` (production wiring for the capture endpoint).

Like the other Nebius components, the per-business data the Protocol does not
carry (``business_id``, style pack, business name, rejected ideas) is bound at
construction: one instance per business/request.

Honesty: the prompt contains only the owner's capture, and the model is told to
invent nothing. Only the first proposed idea is used; its ``title`` (plus the
summary when present) becomes the stored concept. Client errors propagate.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from contentbu.components.nebius import NebiusClient
from contentbu.components.protocols import BusinessContext, IdeaConcept
from contentbu.config import Settings
from contentbu.schemas import CaptureOut
from contentbu.style.types import StylePack

IDEA_PURPOSE = "idea"


class IdeaEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = Field(min_length=1)
    summary: str = ""
    source_capture_ids: list[str] = Field(default_factory=list)


class IdeaResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ideas: list[IdeaEntry] = Field(min_length=1)


class NebiusIdeaGenerator:
    def __init__(
        self,
        client: NebiusClient,
        settings: Settings,
        *,
        business_id: UUID,
        style_pack: StylePack,
        business_name: str,
        rejected_ideas: Sequence[str] = (),
    ) -> None:
        self._client = client
        self._model_id = settings.NEBIUS_FAST_MODEL
        self._business_id = business_id
        self._style_pack = style_pack
        self._business_name = business_name
        self._rejected = list(rejected_ideas)

    async def generate(self, capture: CaptureOut, context: BusinessContext) -> IdeaConcept:
        prompt = self._style_pack.idea_prompt.render(
            business_name=self._business_name,
            topics=list(context.topics),
            audience=list(context.audience),
            captures=[
                {
                    "id": str(capture.id),
                    "content": capture.content,
                    "source_url": "",
                    "captured_at": capture.created_at.isoformat(),
                }
            ],
            rejected_ideas=self._rejected,
        )
        response = await self._client.complete(
            messages=[{"role": "user", "content": prompt}],
            response_schema=IdeaResponse,
            model_id=self._model_id,
            purpose=IDEA_PURPOSE,
            business_id=self._business_id,
        )
        first = response.parsed.ideas[0]
        concept = f"{first.title}: {first.summary}" if first.summary else first.title
        return IdeaConcept(concept=concept)


__all__ = ["IDEA_PURPOSE", "IdeaEntry", "IdeaResponse", "NebiusIdeaGenerator"]
