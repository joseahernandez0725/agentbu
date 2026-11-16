"""The owner's language reaches the idea, generation and review prompts (construction task 5.3)."""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest

from contentbu.components import FakeNebiusClient
from contentbu.components.idea_generator import NebiusIdeaGenerator
from contentbu.components.protocols import BusinessContext
from contentbu.config import Settings
from contentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.style import load_style_pack

NOW = dt.datetime(2026, 11, 10, tzinfo=dt.UTC)
IDEAS = {"ideas": [{"title": "A title", "summary": "A summary.", "source_capture_ids": []}]}


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k")


def _capture(bid):
    return CaptureOut(
        id=uuid4(), business_id=bid, source_type="manual", content="Replaced a shut-off valve",
        classification="business_relevant", created_at=NOW,
    )


BID = uuid4()
CAPTURE = _capture(BID)


async def _idea_prompt(settings, pack_name: str, context: BusinessContext) -> str:
    bid = BID
    fake = FakeNebiusClient([IDEAS])
    gen = NebiusIdeaGenerator(
        fake, settings, business_id=bid, style_pack=load_style_pack(pack_name), business_name="Test Contractor"
    )
    await gen.generate(CAPTURE, context)
    (call,) = fake.calls
    return call.messages[0]["content"]


def test_business_context_carries_the_owner_language_from_the_profile():
    profile = BusinessProfileOut.model_validate(
        {
            "id": uuid4(), "business_id": uuid4(), "name": "Test Contractor", "owner_language": "es",
            "created_at": NOW, "updated_at": NOW,
        }
    )
    assert BusinessContext.from_profile(profile).owner_language == "es"
    assert BusinessContext().owner_language == "en"


async def test_the_construction_idea_prompt_asks_for_spanish_when_the_owner_reads_spanish(settings):
    es = await _idea_prompt(settings, "construction", BusinessContext(owner_language="es"))
    en = await _idea_prompt(settings, "construction", BusinessContext(owner_language="en"))
    assert "write the title and the summary in Spanish, even when the captures are in English" in es
    assert "in Spanish" not in en
    # Next to the output format, where the model gives it the most weight.
    assert es.index("in Spanish") > es.index("Each idea has two separate fields")


async def test_the_professional_services_idea_prompt_asks_for_spanish_when_the_owner_reads_spanish(settings):
    es = await _idea_prompt(settings, "professional-services", BusinessContext(owner_language="es"))
    en = await _idea_prompt(settings, "professional-services", BusinessContext(owner_language="en"))
    assert "write the title and the summary in Spanish, even when the captures are in English" in es
    assert "usted" in es and "in Spanish" not in en
    assert es.index("in Spanish") > es.index("Each idea has two separate fields")
