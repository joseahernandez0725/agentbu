"""Types and Protocols for domain components (task 5.2). Requirements: 3.1, 7.1, 7.2, 10.3."""

import dataclasses

import pytest
from pydantic import ValidationError

from contentbu.components import (
    AdvisoryFlag,
    BusinessContext,
    Classification,
    Classifier,
    Generator,
    IdeaConcept,
    IdeaGenerator,
    LLMReviewer,
)
from contentbu.schemas import RawPost


class _Classifier:
    async def classify(self, content, business_context):
        return Classification.PERSONAL


class _Generator:
    async def generate(self, idea, captures, profile, memory, network, style_pack):
        return RawPost(post_text="x")


class _Reviewer:
    async def review(self, post_text, style_pack):
        return [AdvisoryFlag(rule="r", reason="why")]


class _IdeaGen:
    async def generate(self, capture, context):
        return IdeaConcept(title="c")


@pytest.mark.parametrize(
    ("proto", "impl"),
    [
        (Classifier, _Classifier),
        (Generator, _Generator),
        (LLMReviewer, _Reviewer),
        (IdeaGenerator, _IdeaGen),
    ],
)
def test_minimal_fake_satisfies_protocol(proto, impl):
    assert isinstance(impl(), proto)
    assert not isinstance(object(), proto)


def test_classification_values():
    assert {c.value for c in Classification} == {"business_relevant", "personal"}
    assert Classification("personal") is Classification.PERSONAL
    with pytest.raises(ValueError):
        Classification("other")


def test_business_context_is_frozen_and_only_topics_audience_and_language():
    ctx = BusinessContext(topics=("tax",), audience=("owners",))
    assert [f.name for f in dataclasses.fields(ctx)] == ["topics", "audience", "owner_language"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        ctx.topics = ()  # type: ignore[misc]


def test_business_context_from_profile_drops_other_fields():
    import datetime as dt
    from uuid import uuid4

    from contentbu.schemas import BusinessProfileOut

    now = dt.datetime.now(dt.UTC)
    profile = BusinessProfileOut(
        id=uuid4(),
        business_id=uuid4(),
        created_at=now,
        updated_at=now,
        name="Secret Name",
        topics=["a"],
        audience=["b"],
        voice_samples=["private voice"],
        hard_rules=["rule"],
    )
    ctx = BusinessContext.from_profile(profile)
    assert ctx == BusinessContext(topics=("a",), audience=("b",))
    assert "Secret Name" not in repr(ctx) and "private voice" not in repr(ctx)


def test_flag_and_concept_frozen_and_validated():
    flag = AdvisoryFlag(rule="r", reason="because")
    with pytest.raises(ValidationError):
        flag.rule = "x"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        AdvisoryFlag(rule="", reason="x")
    with pytest.raises(ValidationError):
        AdvisoryFlag(rule="r", reason="")
    with pytest.raises(ValidationError):
        IdeaConcept(title="")
    assert set(AdvisoryFlag.model_fields) == {"rule", "reason"}
