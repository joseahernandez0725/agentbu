"""A reusable test environment: business A (under test), business B (a stranger), tokens for both.

Used by the authentication and secret-hygiene tests. Real test Postgres; fake Nebius
components shared by the whole app so a test can count Nebius calls.
"""

from __future__ import annotations

from uuid import uuid4

import httpx
from capture_support import FakeComponents, issue_token
from sqlalchemy import delete, func, select

from contentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository
from contentbu.components import FakeGenerator
from contentbu.limits import ContentBuLimits
from contentbu.schemas import RawPost
from agentbu.models import (
    Business,
    BusinessProfile,
    Capture,
    RateEvent,
)
from contentbu.models import (
    Claim,
    ContentPost,
    Idea,
    OwnerEdit,
)
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import (
    ClaimInput,
    IdeaInput,
    ContentRepository,
    PostInput,
)

ALL_LABELS = ("mcp", "extension", "pwa")


class Env:
    """Business A (the one under test), business B (a stranger), and tokens for both."""

    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory
        self.fakes = FakeComponents(
            generator=FakeGenerator(default=RawPost(post_text="Hello.", claims=[]))
        )
        # upsert identifies a business by (industry, name): unique names keep Envs apart.
        self.suffix = uuid4().hex[:8]
        self.app = create_app(
            session_factory, component_factory=self.fakes.factory, limits=ContentBuLimits()
        )

    def client(self, **kw) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://t", **kw
        )

    async def setup(self) -> None:
        async with self.session_factory() as s:
            repo = ContentRepository(s)
            a, _, _ = await repo.upsert_business_profile(
                "professional-services", BusinessProfileInput(name=f"Auth Co A {self.suffix}", topics=("tax",))
            )
            b, _, _ = await repo.upsert_business_profile(
                "professional-services", BusinessProfileInput(name=f"Auth Co B {self.suffix}")
            )
            cap = await repo.add_capture(a.id, CaptureInput(content="Taxes are due on 15"))
            idea = await repo.add_idea(a.id, IdeaInput(title="Taxes", capture_ids=(cap.id,)))
            post = await repo.save_post(
                a.id,
                PostInput(
                    idea_id=idea.id, post_text="Taxes are due.", network="linkedin",
                    deterministic_compliant=True, claims=(ClaimInput("Taxes are due", cap.id),),
                ),
            )
            self.a, self.b = a.id, b.id
            self.ids = {"bid": a.id, "cid": cap.id, "iid": idea.id, "pid": post.id}
        sf = self.session_factory
        self.tokens = {label: await issue_token(sf, self.a, label) for label in ALL_LABELS}
        self.b_pwa = await issue_token(sf, self.b, "pwa")
        async with sf() as s:
            repo = TokenRepository(s)
            revoked = await repo.issue(self.a, "pwa")
            await repo.revoke(revoked.token_id)
            self.revoked = revoked.token

    async def teardown(self) -> None:
        async with self.session_factory() as s:
            for bid in (self.a, self.b):
                await s.execute(delete(ContentPost).where(ContentPost.business_id == bid))
                await s.execute(delete(Business).where(Business.id == bid))
            await s.commit()

    async def snapshot(self) -> dict:
        """Everything a refused request could have changed, for business A."""
        async with self.session_factory() as s:
            def count(model, column):
                return s.scalar(select(func.count()).select_from(model).where(column == self.a))

            claims = await s.scalar(
                select(func.count()).select_from(Claim).join(ContentPost).where(ContentPost.business_id == self.a)
            )
            rates = await s.scalar(select(func.count()).select_from(RateEvent))
            posts = (await s.execute(select(ContentPost.status, ContentPost.post_text).where(ContentPost.business_id == self.a))).all()
            ideas = (await s.execute(select(Idea.status).where(Idea.business_id == self.a))).all()
            profile = (await s.execute(select(BusinessProfile.name, BusinessProfile.timezone).where(BusinessProfile.business_id == self.a))).all()
            counter = await ContentRepository(s).get_discarded_count(self.a)
            return {
                "captures": await count(Capture, Capture.business_id),
                "owner_edits": await count(OwnerEdit, OwnerEdit.business_id),
                "claims": claims, "rates": rates, "posts": [tuple(p) for p in posts],
                "ideas": [tuple(i) for i in ideas], "profile": [tuple(p) for p in profile],
                "discarded": counter,
            }
