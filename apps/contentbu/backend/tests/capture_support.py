"""Shared helpers for the capture spec tests (fakes only, real test Postgres)."""

from __future__ import annotations

import re
from contextlib import asynccontextmanager

from sqlalchemy import delete

from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput
from contentbu.repository import ContentRepository

NUMBER_RE = re.compile(r"\d+")


def numbers_in(*texts: str) -> set[str]:
    found: set[str] = set()
    for text in texts:
        found.update(NUMBER_RE.findall(text))
    return found


@asynccontextmanager
async def temp_business(session_factory, name: str = "Capture Co", **profile):
    """A fresh professional-services business; deleted (posts first) on exit."""
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(
                name=name,
                topics=profile.pop("topics", ("tax",)),
                audience=profile.pop("audience", ("smb",)),
                **profile,
            ),
        )
        bid = business.id
        try:
            yield repo, session, bid
        finally:
            await session.rollback()
            # Cleanup runs even when the test body raised or the session is broken: a fresh session, and
            # every row that references the business goes (posts first, then the business; captures, ideas,
            # photos and tokens cascade from it).
            async with session_factory() as cleanup:
                await cleanup.execute(delete(ContentPost).where(ContentPost.business_id == bid))
                await cleanup.execute(delete(Business).where(Business.id == bid))
                await cleanup.commit()
async def issue_token(session_factory, business_id, label: str = "pwa") -> str:
    """A fresh token for the business, created at run time (never a literal)."""
    from agentbu.auth.tokens import TokenRepository

    async with session_factory() as session:
        return (await TokenRepository(session).issue(business_id, label)).token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class FakeComponents:
    """One set of fakes shared by every request of an app, so tests can count Nebius work."""

    def __init__(self, classification=None, generator=None) -> None:
        from contentbu.components import (
            Classification,
            FakeClassifier,
            FakeGenerator,
            FakeIdeaGenerator,
            FakeLLMReviewer,
            FakePhotoDescriber,
        )

        self.describer = FakePhotoDescriber()
        self.classifier = FakeClassifier(default=classification or Classification.BUSINESS_RELEVANT)
        self.ideas = FakeIdeaGenerator()
        self.generator = generator or FakeGenerator()
        self.reviewer = FakeLLMReviewer()

    @property
    def nebius_calls(self) -> int:
        return (
            self.classifier.call_count
            + self.ideas.call_count
            + self.generator.call_count
            + self.reviewer.call_count
            + self.describer.call_count
        )

    async def factory(self, repo, business_id, style_pack):
        from contentbu.api.deps import Components

        return Components(
            classifier=self.classifier,
            idea_generator=self.ideas,
            generator=self.generator,
            llm_reviewer=self.reviewer,
            photo_describer=self.describer,
        )
