"""Example tests for claim resolution (Req 8.1, 8.2, 8.4). (Moved from the base's suite with ``claims.py``, lean-base spec.)"""

from uuid import uuid4

from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawClaim
from contentbu.claims import UNRESOLVED_SOURCE_REASON, dropped_reason, resolve_claims


def test_valid_claim_is_retained_as_uuid():
    cid = uuid4()
    retained, dropped = resolve_claims([RawClaim(text="a", source_capture_id=str(cid))], {cid})
    assert retained == [RetainedClaim(text="a", source_capture_id=cid)]
    assert dropped == []


def test_unknown_uuid_is_dropped():
    raw = RawClaim(text="a", source_capture_id=str(uuid4()))
    retained, dropped = resolve_claims([raw], {uuid4()})
    assert retained == []
    assert dropped == [raw]


def test_malformed_string_is_dropped():
    raw = RawClaim(text="a", source_capture_id="not-a-uuid")
    retained, dropped = resolve_claims([raw], {uuid4()})
    assert (retained, dropped) == ([], [raw])


def test_empty_list():
    assert resolve_claims([], {uuid4()}) == ([], [])


def test_mixed_preserves_order_and_does_not_mutate():
    good1, good2 = uuid4(), uuid4()
    raws = [
        RawClaim(text="1", source_capture_id=str(good1)),
        RawClaim(text="2", source_capture_id="garbage"),
        RawClaim(text="3", source_capture_id=str(good2)),
        RawClaim(text="4", source_capture_id=str(uuid4())),
    ]
    snapshot = list(raws)
    retained, dropped = resolve_claims(raws, {good1, good2})
    assert [c.text for c in retained] == ["1", "3"]
    assert [c.text for c in dropped] == ["2", "4"]
    assert raws == snapshot


def test_duplicates_are_kept():
    cid = uuid4()
    raw = RawClaim(text="same", source_capture_id=str(cid))
    retained, dropped = resolve_claims([raw, raw], {cid})
    assert len(retained) == 2 and dropped == []


def test_dropped_reason_mentions_unresolved_source():
    raw = RawClaim(text="a", source_capture_id="bad")
    assert UNRESOLVED_SOURCE_REASON in dropped_reason(raw)
