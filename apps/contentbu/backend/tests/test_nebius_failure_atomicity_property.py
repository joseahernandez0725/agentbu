"""Property test: a Nebius failure never leaves a broken post behind.

Runs ``generate_content`` against the real test Postgres with a REAL
``NebiusGenerator`` and ``NebiusLLMReviewer``, both wired to one
``FakeNebiusClient`` so the failure comes from the client layer. Hypothesis
picks the failure type and the stage (generation, or review after a good
generation). No network is used.

After a failure: no post/claim/flag rows, the idea is still ``new``, owner data
is untouched, and a human-readable ``NebiusError`` propagated. A retry on the
same idea then saves normally.

The edge case (single timeout, then success) uses the REAL ``NebiusClient``
with a fake OpenAI-like client, since the retry-once lives in the real client.
"""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import openai
import pytest
from hypothesis import given, settings as hsettings, strategies as st
from sqlalchemy import delete, func, select

from contentbu.components import FakeNebiusClient
from contentbu.components.generator import NebiusGenerator
from agentbu.components.nebius import (
    NebiusAPIError,
    NebiusClient,
    NebiusError,
    NebiusParseError,
    NebiusTimeoutError,
)
from contentbu.components.reviewer import NebiusLLMReviewer
from agentbu.config import Settings
from agentbu.models import Business
from contentbu.models import AdvisoryFlag, Claim, ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import GenerationDeps, generate_content
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")
SETTINGS = Settings(
    _env_file=None,
    DATABASE_URL="postgresql+asyncpg://u:p@h/db",
    NEBIUS_API_KEY="test-key",
)
REQ = httpx.Request("POST", "http://fake.invalid/v1/chat/completions")

_ERRORS = {
    "timeout": NebiusTimeoutError,
    "parse": NebiusParseError,
    "api": NebiusAPIError,
}


def _good_post(cap_id) -> RawPost:
    return RawPost(
        post_text="Quarterly estimated taxes are due soon.",
        claims=[RawClaim(text="Due soon", source_capture_id=str(cap_id))],
    )


async def _cleanup(session_factory, business_id):
    async with session_factory() as c:
        await c.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
        await c.execute(delete(Business).where(Business.id == business_id))
        await c.commit()


async def _counts(session, business_id) -> tuple[int, int, int]:
    posts = await session.scalar(
        select(func.count()).select_from(ContentPost).where(ContentPost.business_id == business_id)
    )
    claims = await session.scalar(
        select(func.count())
        .select_from(Claim)
        .join(ContentPost, Claim.content_post_id == ContentPost.id)
        .where(ContentPost.business_id == business_id)
    )
    flags = await session.scalar(
        select(func.count())
        .select_from(AdvisoryFlag)
        .join(ContentPost, AdvisoryFlag.content_post_id == ContentPost.id)
        .where(ContentPost.business_id == business_id)
    )
    return posts, claims, flags


async def _owner_snapshot(repo: ContentRepository, business_id):
    profile = await repo.get_profile(business_id)
    ideas = sorted(
        (str(i.id), i.status, i.title)
        for i in await repo.list_ideas(business_id)
    )
    edits = len(await repo.list_owner_edits(business_id))
    return profile.name, ideas, edits, sorted(str(c) for c in await repo.get_capture_ids(business_id))


async def _setup(session_factory):
    async with session_factory() as s:
        repo = ContentRepository(s)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Atomic Co")
        )
        return business.id


# Feature: skeleton-core, Property 10: Nebius Failure Atomicity
# Validates: Requirements 17.1, 17.2, 17.3
@hsettings(max_examples=100, deadline=None)
@given(
    kind=st.sampled_from(sorted(_ERRORS)),
    stage=st.sampled_from(["generation", "review"]),
    network=st.sampled_from(["linkedin", "x"]),
)
async def test_nebius_failure_saves_nothing(session_factory, kind, stage, network):
    business_id = await _setup(session_factory)
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            cap = await repo.add_capture(business_id, CaptureInput(content="Source body"))
            idea = await repo.add_idea(
                business_id, IdeaInput(title="Taxes", capture_ids=(cap.id,))
            )
            before_counts = await _counts(session, business_id)
            before_owner = await _owner_snapshot(repo, business_id)

            failure = _ERRORS[kind]()
            script = [failure] if stage == "generation" else [_good_post(cap.id), failure]
            fake = FakeNebiusClient(script)
            deps = GenerationDeps(
                repo,
                NebiusGenerator(fake, SETTINGS, business_id=business_id),
                NebiusLLMReviewer(fake, SETTINGS, business_id=business_id),
                PACK,
            )

            with pytest.raises(NebiusError) as exc_info:
                await generate_content(deps, business_id, idea.id, network)
            assert isinstance(exc_info.value, _ERRORS[kind])
            assert str(exc_info.value).strip()
            assert len(fake.calls) == (1 if stage == "generation" else 2)

            # Nothing persisted (check from a fresh session), idea untouched.
            async with session_factory() as check:
                assert await _counts(check, business_id) == before_counts == (0, 0, 0)
                check_repo = ContentRepository(check)
                assert (await check_repo.get_idea(business_id, idea.id)).status == "new"
                assert await _owner_snapshot(check_repo, business_id) == before_owner

            # The idea remains selectable: a retry saves normally.
            ok = FakeNebiusClient([_good_post(cap.id), {"flags": []}])
            deps_ok = GenerationDeps(
                repo,
                NebiusGenerator(ok, SETTINGS, business_id=business_id),
                NebiusLLMReviewer(ok, SETTINGS, business_id=business_id),
                PACK,
            )
            result = await generate_content(deps_ok, business_id, idea.id, network)
            assert result.post.status == "draft"
            async with session_factory() as check:
                assert (await _counts(check, business_id))[0] == 1
                assert (await ContentRepository(check).get_idea(business_id, idea.id)).status == "used"
    finally:
        await _cleanup(session_factory, business_id)


class _FakeOpenAI:
    """Replays scripted outcomes for ``chat.completions.create``."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def _completion(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=None,
    )


async def test_single_timeout_then_success_saves_post_and_marks_used(session_factory):
    business_id = await _setup(session_factory)
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            cap = await repo.add_capture(business_id, CaptureInput(content="Source body"))
            idea = await repo.add_idea(
                business_id, IdeaInput(title="Taxes", capture_ids=(cap.id,))
            )
            assert (await repo.get_idea(business_id, idea.id)).status == "new"

            fake_openai = _FakeOpenAI(
                openai.APITimeoutError(request=REQ),  # transparent retry
                _completion(_good_post(cap.id).model_dump_json()),
                _completion('{"flags": []}'),
            )
            client = NebiusClient(SETTINGS, client=fake_openai)
            deps = GenerationDeps(
                repo,
                NebiusGenerator(client, SETTINGS, business_id=business_id),
                NebiusLLMReviewer(client, SETTINGS, business_id=business_id),
                PACK,
            )

            result = await generate_content(deps, business_id, idea.id, "linkedin")

            assert fake_openai.calls == 3  # timeout + retry + review
            assert result.post.status == "draft"
            # Post and `used` status are visible together to a separate session.
            async with session_factory() as check:
                assert await _counts(check, business_id) == (1, 1, 0)
                assert (await ContentRepository(check).get_idea(business_id, idea.id)).status == "used"
    finally:
        await _cleanup(session_factory, business_id)
