"""Unit tests for Pydantic API schemas (no database).

The shapes of ideas and posts left the base with the lean-base spec; the app that owns them tests them in its own suite.
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from pydantic import ValidationError

from agentbu import models
from agentbu.schemas import (
    BusinessOut,
    BusinessProfileOut,
    CaptureOut,
    NebiusCallLogOut,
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


def _examples():
    return [
        BusinessOut(id=uuid.uuid4(), style_pack="professional-services", created_at=NOW),
        BusinessProfileOut(
            id=uuid.uuid4(), business_id=uuid.uuid4(), name="ContaBu",
            description=None, audience=["a"], topics=["t"], trusted_sources=["irs.gov"],
            voice_samples=["v"], hard_rules=["h"], created_at=NOW, updated_at=NOW,
        ),
        UpdateProfileIn(name="ContaBu", topics=["t"]),
        _capture(),
        NebiusCallLogOut(
            id=uuid.uuid4(), business_id=uuid.uuid4(), model_id="m", input_tokens=1,
            output_tokens=2, estimated_cost=Decimal("0.00000123"), latency_ms=5,
            purpose="generate", created_at=NOW,
        ),
    ]


@pytest.mark.parametrize("obj", _examples(), ids=lambda o: type(o).__name__)
@pytest.mark.parametrize("by_alias", [False, True])
def test_json_round_trip(obj, by_alias):
    data = obj.model_dump_json(by_alias=by_alias)
    assert type(obj).model_validate_json(data) == obj


def test_capture_converts_from_an_orm_object_without_db():
    cap_id = uuid.uuid4()
    cap = models.Capture(
        id=cap_id, business_id=uuid.uuid4(), source_type="manual", content="c",
        classification="business_relevant", created_at=NOW,
        source_url="", source_title="", origin_app="", captured_at=NOW, sources=[],
        verified=True, media_type="", owner_note="", photo_description="",
    )
    assert CaptureOut.model_validate(cap).id == cap_id


def test_retained_claim_validates_uuid():
    good = uuid.uuid4()
    assert RetainedClaim(text="c", source_capture_id=str(good)).source_capture_id == good
    with pytest.raises(ValidationError):
        RetainedClaim(text="c", source_capture_id="nope")
