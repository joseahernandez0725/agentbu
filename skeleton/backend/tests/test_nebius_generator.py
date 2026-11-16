"""NebiusGenerator tests (task 5.5). Fakes only: no network."""

from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

from contentbu.components import FakeNebiusClient, Generator, NebiusGenerator
from contentbu.components.generator import multi_language_schema
from contentbu.components.nebius import NebiusAPIError, NebiusParseError, NebiusTimeoutError
from contentbu.config import Settings
from contentbu.schemas import (
    BusinessProfileOut,
    CaptureOut,
    GenerationMemory,
    IdeaOut,
    OwnerEditMemory,
    RawPost,
)

_PACK_FILE = (
    Path(__file__).resolve().parents[3] / "apps" / "professional-services" / "style" / "pack.py"
)
NOW = dt.datetime(2026, 11, 10, tzinfo=dt.UTC)


@pytest.fixture(scope="module")
def pack():
    spec = importlib.util.spec_from_file_location("_ps_pack_for_generator", _PACK_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_pack()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="test-key",
        NEBIUS_TEXT_MODEL="acme/text-test",
    )


def _capture(bid, content):
    return CaptureOut(
        id=uuid4(),
        business_id=bid,
        source_type="text",
        content=content,
        classification="business_relevant",
        created_at=NOW,
    )


def _inputs(memory=None):
    bid = uuid4()
    caps = [_capture(bid, "Q3 estimated payment due Sept 15"), _capture(bid, "Safe harbor rule")]
    idea = IdeaOut(
        id=uuid4(), business_id=bid, status="new", title="Quarterly taxes explained",
        captures=caps, created_at=NOW, updated_at=NOW,
    )
    profile = BusinessProfileOut(
        id=uuid4(), business_id=bid, created_at=NOW, updated_at=NOW,
        name="ContaBu", description="AI bookkeeping", audience=["freelancers"],
        topics=["taxes"], trusted_sources=["irs.gov"],
        voice_samples=["Voice sample ONE", "Voice sample TWO"],
        hard_rules=["Business-specific rule"],
    )
    memory = memory or GenerationMemory(
        owner_edits=[
            OwnerEditMemory(previous_text="edit-before-A", new_text="edit-after-A"),
            OwnerEditMemory(previous_text="edit-before-B", new_text="edit-after-B"),
        ],
        rejected_ideas=["rejected idea X", "rejected idea Y"],
    )
    return bid, idea, caps, profile, memory


async def _run(fake, settings, pack, memory=None, network="linkedin"):
    bid, idea, caps, profile, memory = _inputs(memory)
    gen = NebiusGenerator(fake, settings, business_id=bid)
    result = await gen.generate(idea, caps, profile, memory, pack.network(network), pack)
    return bid, caps, result


OK = {"post_text": "- point", "claims": [{"text": "c", "source_capture_id": "x"}]}


async def test_call_parameters_and_result(settings, pack):
    fake = FakeNebiusClient([OK])
    bid, _, result = await _run(fake, settings, pack)
    (call,) = fake.calls
    assert call.model_id == "acme/text-test"
    assert call.purpose == "generation"
    assert call.business_id == bid
    assert call.response_schema == multi_language_schema(("en",))
    assert isinstance(result, RawPost)
    assert result.post_text == "- point"


def test_response_schema_uses_snake_case_fields():
    props = RawPost.model_json_schema()["properties"]
    assert set(props) == {"post_text", "claims"}
    assert RawPost.model_validate_json('{"post_text": "t", "claims": []}').post_text == "t"


async def test_prompt_contains_all_inputs(settings, pack):
    fake = FakeNebiusClient([OK])
    _, caps, _ = await _run(fake, settings, pack)
    (call,) = fake.calls
    assert len(call.messages) == 1
    prompt = call.messages[0]["content"]
    for text in (
        "Voice sample ONE", "Voice sample TWO",
        "edit-before-A", "edit-after-A", "edit-before-B", "edit-after-B",
        "rejected idea X", "rejected idea Y",
        "ContaBu", "freelancers", "Quarterly taxes explained",
        "LinkedIn", "3000", "Business-specific rule",
        "No personalized tax advice",
        'Use bullet points ("- ")', "Do not add any number",
    ):
        assert text in prompt
    for c in caps:
        assert f"[capture {c.id}]" in prompt
        assert c.content in prompt


async def test_network_limit_follows_network(settings, pack):
    fake = FakeNebiusClient([OK])
    await _run(fake, settings, pack, network="x")
    prompt = fake.calls[0].messages[0]["content"]
    assert "at most 280 characters" in prompt


async def test_bogus_claim_ids_pass_through_verbatim(settings, pack):
    raw = {
        "post_text": "t",
        "claims": [
            {"text": "a", "source_capture_id": "not-a-uuid"},
            {"text": "b", "source_capture_id": str(uuid4())},
        ],
    }
    fake = FakeNebiusClient([raw])
    _, _, result = await _run(fake, settings, pack)
    assert [c.source_capture_id for c in result.claims] == [
        "not-a-uuid",
        raw["claims"][1]["source_capture_id"],
    ]


async def test_empty_memory_renders(settings, pack):
    fake = FakeNebiusClient([OK])
    await _run(fake, settings, pack, memory=GenerationMemory())
    prompt = fake.calls[0].messages[0]["content"]
    assert "past edits" not in prompt
    assert "rejected these ideas" not in prompt


@pytest.mark.parametrize("error", [NebiusParseError(), NebiusTimeoutError(), NebiusAPIError()])
async def test_errors_propagate_unchanged(error, settings, pack):
    fake = FakeNebiusClient([error])
    with pytest.raises(type(error)) as info:
        await _run(fake, settings, pack)
    assert info.value is error


def test_satisfies_generator_protocol(settings):
    assert isinstance(NebiusGenerator(FakeNebiusClient(), settings, business_id=uuid4()), Generator)


# -- several languages (construction spec) ----------------------------------------------------------------
from contentbu.style import load_style_pack  # noqa: E402


async def test_multi_language_pack_gets_a_schema_with_one_required_text_per_language_and_the_context(settings):
    pack = load_style_pack("construction")
    bid, idea, caps, profile, memory = _inputs(
        GenerationMemory(
            owner_edits=[OwnerEditMemory(previous_text="antes", new_text="despues", language="es")],
            rejected_ideas=[],
        )
    )
    profile = profile.model_copy(update={"rule_data": {"license_number": "0000000", "license_state": "CA"}, "owner_language": "es"})
    fake = FakeNebiusClient([{"texts": {"en": "English.", "es": "Español."}, "claims": []}])
    gen = NebiusGenerator(fake, settings, business_id=bid)
    result = await gen.generate(idea, caps, profile, memory, pack.network("instagram"), pack)
    (call,) = fake.calls
    schema = call.response_schema
    assert isinstance(schema, dict)
    assert schema["required"] == ["texts", "claims"]
    assert schema["properties"]["texts"]["required"] == ["en", "es"]
    assert set(schema["properties"]["texts"]["properties"]) == {"en", "es"}
    assert isinstance(result, RawPost) and result.texts == {"en": "English.", "es": "Español."}
    prompt = call.messages[0]["content"]
    assert "CSLB Lic. #0000000" in prompt  # the exact line the texts must end with
    assert "English and Spanish" in prompt or "en and es" in prompt
    assert "[es]" in prompt and "despues" in prompt  # the edit, under its language


async def test_invalid_rule_data_does_not_crash_the_prompt(settings):
    pack = load_style_pack("construction")
    bid, idea, caps, profile, memory = _inputs()
    profile = profile.model_copy(update={"rule_data": {"license_number": "bad", "license_state": "NY"}})
    fake = FakeNebiusClient([{"texts": {"en": "a", "es": "b"}, "claims": []}])
    await NebiusGenerator(fake, settings, business_id=bid).generate(
        idea, caps, profile, memory, pack.network("facebook"), pack
    )
    assert "CSLB" not in fake.calls[0].messages[0]["content"]


async def test_a_one_language_request_sends_the_per_language_schema_with_the_text_required(settings, pack):
    fake = FakeNebiusClient([OK])
    await _run(fake, settings, pack)
    schema = fake.calls[0].response_schema
    assert schema == multi_language_schema(("en",))
    assert schema["properties"]["texts"]["required"] == ["en"]


def test_the_text_schema_has_no_length_or_pattern_constraint_because_they_remove_the_line_breaks():
    """Real Nebius calls (scripts/newline_check.py): with minLength or pattern on a text, the model wrote no \\n at all."""
    for languages in (("en",), ("en", "es")):
        for prop in multi_language_schema(languages)["properties"]["texts"]["properties"].values():
            assert prop == {"type": "string"}
