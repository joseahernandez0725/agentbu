"""Nebius-backed ``Classifier`` (task 5.4, Requirements 3.1, 3.3).

Design note: the ``Classifier`` Protocol is ``classify(content, business_context)``
and carries neither a ``business_id`` (needed by ``NebiusClient.complete`` for
call logging) nor a style pack (the prompt template lives there). Rather than
widen the Protocol or ``BusinessContext``, both are **bound at construction**:
the service layer creates one ``NebiusClassifier`` per business/request.

Fail safe: errors from the client (``NebiusParseError``, ``NebiusTimeoutError``,
``NebiusAPIError``) propagate unchanged. The classifier never guesses a label.
The owner's content is only placed in the prompt; it is never logged here.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from contentbu.components.nebius import NebiusClient
from contentbu.components.protocols import BusinessContext, Classification
from contentbu.config import Settings
from contentbu.style.types import StylePack

CLASSIFICATION_PURPOSE = "classification"


class ClassificationResponse(BaseModel):
    """Structured output: ``{"classification": "business_relevant" | "personal"}``."""

    model_config = ConfigDict(extra="forbid")

    classification: Literal["business_relevant", "personal"]


class NebiusClassifier:
    def __init__(
        self,
        client: NebiusClient,
        settings: Settings,
        *,
        business_id: UUID,
        style_pack: StylePack,
    ) -> None:
        self._client = client
        self._model_id = settings.NEBIUS_FAST_MODEL
        self._business_id = business_id
        self._style_pack = style_pack

    async def classify(self, content: str, business_context: BusinessContext) -> Classification:
        prompt = self._style_pack.classification_prompt.render(
            topics=list(business_context.topics),
            audience=list(business_context.audience),
            content=content,
        )
        response = await self._client.complete(
            messages=[{"role": "user", "content": prompt}],
            response_schema=ClassificationResponse,
            model_id=self._model_id,
            purpose=CLASSIFICATION_PURPOSE,
            business_id=self._business_id,
        )
        return Classification(response.parsed.classification)


__all__ = ["CLASSIFICATION_PURPOSE", "ClassificationResponse", "NebiusClassifier"]
