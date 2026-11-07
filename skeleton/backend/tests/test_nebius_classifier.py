"""NebiusClassifier tests (task 5.4). Fakes only: no network."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

from contentbu.components import (
    BusinessContext,
    Classification,
    Classifier,
    ClassificationResponse,
    FakeNebiusClient,
    NebiusClassifier,
)
from contentbu.components.nebius import NebiusAPIError, NebiusParseError, NebiusTimeoutError
from contentbu.config import Settings

_PACK_FILE = (
    Path(__file__).resolve().parents[3] / "apps" / "professional-services" / "style" / "pack.py"
)

CONTEXT = BusinessContext(topics=("quarterly taxes", "payroll"), audience=("freelancers",))
CONTENT = "How estimated quarterly taxes work"


@pytest.fixture(scope="module")
def pack():
    spec = importlib.util.spec_from_file_location("_ps_pack_for_classifier", _PACK_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_pack()


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="test-key",
        NEBIUS_FAST_MODEL="acme/fast-test",
    )


def make(fake, settings, pack, business_id=None):
    return NebiusClassifier(
        fake, settings, business_id=business_id or uuid4(), style_pack=pack
    )


@pytest.mark.parametrize("label", ["business_relevant", "personal"])
async def test_returns_each_classification(label, settings, pack):
    fake = FakeNebiusClient([{"classification": label}])
    result = await make(fake, settings, pack).classify(CONTENT, CONTEXT)
    assert result is Classification(label)


async def test_call_parameters(settings, pack):
    bid = uuid4()
    fake = FakeNebiusClient([{"classification": "personal"}])
    await make(fake, settings, pack, bid).classify(CONTENT, CONTEXT)
    (call,) = fake.calls
    assert call.model_id == "acme/fast-test"
    assert call.purpose == "classification"
    assert call.business_id == bid
    assert call.response_schema is ClassificationResponse


async def test_prompt_has_content_topics_audience_only(settings, pack):
    fake = FakeNebiusClient([{"classification": "personal"}])
    await make(fake, settings, pack).classify(CONTENT, CONTEXT)
    (call,) = fake.calls
    assert len(call.messages) == 1
    prompt = call.messages[0]["content"]
    for text in (CONTENT, "quarterly taxes", "payroll", "freelancers"):
        assert text in prompt
    expected = pack.classification_prompt.render(
        topics=list(CONTEXT.topics), audience=list(CONTEXT.audience), content=CONTENT
    )
    assert prompt == expected


@pytest.mark.parametrize(
    "error", [NebiusParseError(), NebiusTimeoutError(), NebiusAPIError()]
)
async def test_errors_propagate_unchanged(error, settings, pack):
    fake = FakeNebiusClient([error])
    with pytest.raises(type(error)) as info:
        await make(fake, settings, pack).classify(CONTENT, CONTEXT)
    assert info.value is error


async def test_unusable_label_is_parse_error(settings, pack):
    fake = FakeNebiusClient([{"classification": "maybe"}])
    with pytest.raises(NebiusParseError):
        await make(fake, settings, pack).classify(CONTENT, CONTEXT)


def test_satisfies_classifier_protocol(settings, pack):
    assert isinstance(make(FakeNebiusClient(), settings, pack), Classifier)
