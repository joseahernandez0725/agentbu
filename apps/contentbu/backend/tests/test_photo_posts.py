"""Construction task 3.7: a post from a photo idea uses the photo; plus the claims rule of the generation prompt.

Fakes only, real test Postgres. The business is fictional (``Test Contractor``, license ``0000000``).
"""
from __future__ import annotations

import datetime as dt

import httpx
import pytest
from photo_support import make_image, temp_construction_business

from contentbu.api.app import create_app
from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.limits import ContentBuLimits
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import GenerationDeps, InvalidTransitionError, approve_post, generate_content
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("construction")
PS_PACK = load_style_pack("professional-services")
LINE = "CSLB Lic. #0000000"
JPEG = make_image("JPEG", exif=False)


def _photo(note: str, description: str, *, at: dt.datetime | None = None) -> CaptureInput:
    return CaptureInput(
        content=f"Owner's note: {note}\n\nWhat the photo shows: {description}",
        media_type="photo",
        owner_note=note,
        photo_description=description,
        photo_jpeg=JPEG,
        captured_at=at,
    )


def _texts(en: str, es: str) -> dict[str, str]:
    return {"en": f"{en}\n{LINE}", "es": f"{es}\n{LINE}"}


async def _generate(repo, bid, idea_id, generator, pack=PACK, network="instagram"):
    return await generate_content(GenerationDeps(repo, generator, FakeLLMReviewer(), pack), bid, idea_id, network)


async def test_a_post_from_a_photo_idea_carries_the_photo_id_and_url_and_keeps_its_claim(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        cap = await repo.add_capture(bid, _photo("Replaced the shutoff valve", "A new brass valve under a sink."))
        idea = await repo.add_idea(bid, IdeaInput(title="Shutoff valves", capture_ids=(cap.id,)))
        claim = RawClaim(text="We replaced the shutoff valve.", source_capture_id=str(cap.id))
        generator = FakeGenerator(default=RawPost(
            texts=_texts("We replaced the shutoff valve.", "Cambiamos la llave de paso."), claims=[claim]
        ))
        post = (await _generate(repo, bid, idea.id, generator)).post
        assert post.photo_capture_id == cap.id
        assert post.photo_url == f"/businesses/{bid}/captures/{cap.id}/photo"
        assert [(c.text, c.source_capture_id) for c in post.claims] == [(claim.text, cap.id)]
        assert post.deterministic_compliant, post.non_compliance_reason
        # The generator saw the photo fields of the capture.
        (seen,) = generator.calls[0].captures
        assert (seen.media_type, seen.owner_note, seen.photo_description) == (
            "photo", "Replaced the shutoff valve", "A new brass valve under a sink."
        )
        # The stored post and the API agree.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(session_factory, limits=ContentBuLimits())), base_url="http://t"
        ) as client:
            body = (await client.get(f"/api/businesses/{bid}/posts/{post.id}")).json()
        assert body["photo_capture_id"] == str(cap.id) and body["photo_url"] == post.photo_url


async def test_the_first_photo_capture_by_creation_time_is_the_posts_photo(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        text = await repo.add_capture(bid, CaptureInput(content="A fictional research note."))
        first = await repo.add_capture(bid, _photo("before", "An old valve."))
        second = await repo.add_capture(bid, _photo("after", "A new valve."))
        idea = await repo.add_idea(bid, IdeaInput(title="Valves", capture_ids=(second.id, text.id, first.id)))
        generator = FakeGenerator(default=RawPost(texts=_texts("A valve.", "Una llave."), claims=[]))
        post = (await _generate(repo, bid, idea.id, generator)).post
        assert post.photo_capture_id == first.id


async def test_the_text_only_flow_is_unchanged(session_factory):
    async with temp_construction_business(session_factory, pack="professional-services") as (repo, _s, bid):
        cap = await repo.add_capture(bid, CaptureInput(content="A fictional tax note."))
        idea = await repo.add_idea(bid, IdeaInput(title="Taxes", capture_ids=(cap.id,)))
        generator = FakeGenerator.with_sources("A short post.", [cap.id])
        post = (await _generate(repo, bid, idea.id, generator, pack=PS_PACK, network="linkedin")).post
        assert post.photo_capture_id is None and post.photo_url is None
        assert post.texts == {"en": "A short post."} and post.deterministic_compliant


# -- the claims rule (the fix found in a real call) ------------------------------------------------------------------
def _render_generation(captures):
    return PACK.generation_prompt.render(
        business_name="Test Contractor", description="Fictional.", audience=["Homeowners"], voice_samples=["v"],
        owner_edits=[], rejected_ideas=[], idea_title="Valves", idea_summary="s", captures=captures,
        today="Saturday", network_name="Instagram", max_length=2200, hard_rules=[], languages=["en", "es"],
        required_lines=[LINE], owner_language="es", business_facts={},
    )


def test_the_generation_prompt_requires_a_claim_for_every_factual_sentence():
    prompt = _render_generation([])
    assert "Claims are required, not optional." in prompt
    assert "Every sentence that states a fact about the job" in prompt
    assert 'has an empty "claims" list is wrong' in prompt


def test_the_generation_prompt_shows_a_photo_capture_as_the_jobs_source():
    photo = {
        "id": "cap-photo", "content": "ignored for photos", "source_url": "", "source_title": "", "origin_app": "",
        "verified": True, "kind": "research", "media_type": "photo",
        "owner_note": "Replaced the valve", "photo_description": "A brass valve.",
    }
    prompt = _render_generation([photo])
    assert "[capture cap-photo] [photo of the owner's real job" in prompt
    assert "Owner's note: Replaced the valve" in prompt and "What the photo shows: A brass valve." in prompt
    assert "ignored for photos" not in prompt


async def test_a_post_with_facts_and_no_claims_is_shown_to_the_owner_as_such(session_factory):
    """What the owner sees when the model states facts from the capture but returns no claims.

    The design has two deterministic places: the post's ``claims`` list is empty (the Post View shows its
    "no claims" state), and every figure is uncovered (``number_coverage`` fails, naming it), which blocks
    Approve. A fact with no figure is not caught deterministically; only the advisory review can flag it.
    """
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        cap = await repo.add_capture(bid, _photo("Replaced 2 GFCI outlets", "Two new outlets on a kitchen wall."))
        idea = await repo.add_idea(bid, IdeaInput(title="GFCI outlets", capture_ids=(cap.id,)))
        generator = FakeGenerator(default=RawPost(
            texts=_texts("We replaced 2 GFCI outlets in this kitchen.", "Cambiamos 2 enchufes GFCI en esta cocina."),
            claims=[],
        ))
        post = (await _generate(repo, bid, idea.id, generator)).post
        assert post.claims == []
        assert not post.deterministic_compliant
        failure = next(f for f in post.failed_checks if f.check == "number_coverage")
        assert "2" in failure.data["numbers"]
        with pytest.raises(InvalidTransitionError):
            await approve_post(repo, bid, post.id)
        # The license line's digits are never what fails.
        assert "0000000" not in failure.data["numbers"]
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(session_factory, limits=ContentBuLimits())), base_url="http://t"
        ) as client:
            body = (await client.get(f"/api/businesses/{bid}/posts/{post.id}")).json()
        assert body["claims"] == [] and body["deterministic_compliant"] is False
        assert any(f["check"] == "number_coverage" for f in body["failed_checks"])
