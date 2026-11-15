"""Unit tests for Pydantic API schemas (no database)."""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from pydantic import ValidationError

from contentbu import models
from contentbu.schemas import (
    AdvisoryFlagOut,
    BusinessOut,
    BusinessProfileOut,
    CaptureOut,
    CaptureSubmitIn,
    CaptureSubmitOut,
    ClaimOut,
    ContentPostOut,
    EditPostIn,
    GenerationMemory,
    IdeaOut,
    NebiusCallLogOut,
    OwnerEditMemory,
    RawPost,
    RetainedClaim,
    UpdateProfileIn,
)

NOW = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)


def _capture() -> CaptureOut:
    return CaptureOut(
        id=uuid.uuid4(),
        business_id=uuid.uuid4(),
        source_type="manual",
        content="IRS quarterly dates",
        classification="business_relevant",
        created_at=NOW,
    )


def _idea() -> IdeaOut:
    cap = _capture()
    return IdeaOut(
        id=uuid.uuid4(),
        business_id=cap.business_id,
        status="new",
        title="Quarterly taxes",
        captures=[cap],
        created_at=NOW,
        updated_at=NOW,
    )


def _post() -> ContentPostOut:
    return ContentPostOut(
        id=uuid.uuid4(),
        business_id=uuid.uuid4(),
        idea_id=uuid.uuid4(),
        post_text="Q3 due Sep 15",
        network="x",
        status="draft",
        deterministic_compliant=True,
        claims=[ClaimOut(id=uuid.uuid4(), text="Sep 15", source_capture_id=uuid.uuid4())],
        advisory_flags=[AdvisoryFlagOut(id=uuid.uuid4(), rule="r", reason="why")],
        created_at=NOW,
        updated_at=NOW,
    )


def _examples():
    return [
        BusinessOut(id=uuid.uuid4(), style_pack="professional-services", created_at=NOW),
        BusinessProfileOut(
            id=uuid.uuid4(), business_id=uuid.uuid4(), name="ContaBu",
            description=None, audience=["a"], topics=["t"], trusted_sources=["irs.gov"],
            voice_samples=["v"], hard_rules=["h"], created_at=NOW, updated_at=NOW,
        ),
        UpdateProfileIn(name="ContaBu", topics=["t"]),
        CaptureSubmitIn(content="hello", owner_override=True),
        _capture(),
        _idea(),
        CaptureSubmitOut(discarded_count=2, override_available=True),
        CaptureSubmitOut(idea=_idea()),
        _post(),
        EditPostIn(post_text="new"),
        NebiusCallLogOut(
            id=uuid.uuid4(), business_id=uuid.uuid4(), model_id="m", input_tokens=1,
            output_tokens=2, estimated_cost=Decimal("0.00000123"), latency_ms=5,
            purpose="generate", created_at=NOW,
        ),
        GenerationMemory(
            owner_edits=[OwnerEditMemory(previous_text="a", new_text="b")],
            rejected_ideas=["x"],
        ),
    ]


@pytest.mark.parametrize("obj", _examples(), ids=lambda o: type(o).__name__)
@pytest.mark.parametrize("by_alias", [False, True])
def test_json_round_trip(obj, by_alias):
    data = obj.model_dump_json(by_alias=by_alias)
    assert type(obj).model_validate_json(data) == obj


def test_aliases_are_snake_case():
    assert "post_text" in EditPostIn(post_text="x").model_dump(by_alias=True)


def test_from_attributes_converts_orm_objects_without_db():
    biz_id, idea_id, cap_id, post_id = (uuid.uuid4() for _ in range(4))
    cap = models.Capture(
        id=cap_id, business_id=biz_id, source_type="manual", content="c",
        classification="business_relevant", created_at=NOW,
        source_url="", source_title="", origin_app="", captured_at=NOW, sources=[],
        verified=True, media_type="", owner_note="", photo_description="",
    )
    idea = models.Idea(
        id=idea_id, business_id=biz_id, status="new", title="k", summary="",
        created_at=NOW, updated_at=NOW,
    )
    idea.captures = [cap]
    post = models.ContentPost(
        id=post_id, business_id=biz_id, idea_id=idea_id, post_text="p", network="x",
        status="draft", deterministic_compliant=False, non_compliance_reason="long",
        failed_checks=[{"check": "length_limit", "reason": "long", "data": {}}],
        created_at=NOW, updated_at=NOW,
    )
    post.claims = [
        models.Claim(id=uuid.uuid4(), content_post_id=post_id, text="t",
                     source_capture_id=cap_id, created_at=NOW)
    ]
    post.advisory_flags = [
        models.AdvisoryFlag(id=uuid.uuid4(), content_post_id=post_id, rule="r",
                            reason="y", created_at=NOW)
    ]
    idea_out = IdeaOut.model_validate(idea)
    assert idea_out.captures[0].id == cap_id
    post_out = ContentPostOut.model_validate(post)
    assert post_out.claims[0].source_capture_id == cap_id
    assert post_out.advisory_flags[0].rule == "r"
    assert post_out.non_compliance_reason == "long"
    assert post_out.failed_checks[0].check == "length_limit"


def test_raw_post_parses_from_json_keeping_source_id_as_str():
    raw = RawPost.model_validate_json(
        '{"post_text": "hi", "claims": [{"text": "c", "source_capture_id": "not-a-uuid"}]}'
    )
    assert raw.claims[0].source_capture_id == "not-a-uuid"


def test_retained_claim_validates_uuid():
    good = uuid.uuid4()
    assert RetainedClaim(text="c", source_capture_id=str(good)).source_capture_id == good
    with pytest.raises(ValidationError):
        RetainedClaim(text="c", source_capture_id="nope")
    with pytest.raises(ValidationError):
        ClaimOut(id="bad", text="c", source_capture_id=good)


def test_capture_submit_out_requires_exactly_one_outcome():
    with pytest.raises(ValidationError):
        CaptureSubmitOut()
    with pytest.raises(ValidationError):
        CaptureSubmitOut(discarded_count=1, override_available=True, idea=_idea())
    with pytest.raises(ValidationError):
        CaptureSubmitOut(discarded_count=1)


def test_invalid_status_rejected():
    data = _post().model_dump()
    data["status"] = "bogus"
    with pytest.raises(ValidationError):
        ContentPostOut.model_validate(data)
