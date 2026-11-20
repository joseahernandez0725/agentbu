"""Property test: API data models survive a JSON serialize/deserialize round-trip.

Pure test: no DB, no mocks. Strategies are built from the Pydantic schemas. The shapes of ideas and posts left the base with
the lean-base spec; the app that owns them runs the same property in its own suite.
"""

from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentbu.schemas import (
    BusinessOut,
    BusinessProfileOut,
    CaptureOut,
    NebiusCallLogOut,
    RetainedClaim,
    UpdateProfileIn,
)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_spanish = st.sampled_from(["áéíóúñ", "¿Qué tal? ¡Hola!", "Ünïcode ✓ 日本語", "contratista"])
texts = st.one_of(st.text(max_size=60), _spanish, st.builds(lambda a, b: a + b, _spanish, st.text(max_size=20)))
nonempty_texts = texts.filter(lambda s: len(s) >= 1)
opt_texts = st.none() | texts
text_lists = st.lists(texts, max_size=4)

uuids = st.uuids()
# Timezone-aware datetimes with fixed UTC offsets (what JSON/ISO 8601 and
# Postgres timestamptz carry). Named IANA zones are excluded on purpose: JSON
# keeps only the offset, and per PEP 495 an ambiguous/gap ZoneInfo time never
# compares equal to the same instant in another tzinfo, so it cannot round-trip
# by `==` even though the instant is preserved.
fixed_offsets = st.integers(min_value=-(23 * 60 + 59), max_value=23 * 60 + 59).map(
    lambda minutes: dt.timezone(dt.timedelta(minutes=minutes))
)
datetimes = st.datetimes(
    min_value=dt.datetime(1970, 1, 2),
    max_value=dt.datetime(2100, 1, 1),
    timezones=st.just(dt.UTC) | fixed_offsets,
)
decimals = st.decimals(min_value=0, max_value=10**6, places=6, allow_nan=False, allow_infinity=False)
small_ints = st.integers(min_value=0, max_value=10**9)

businesses = st.builds(BusinessOut, id=uuids, style_pack=texts, created_at=datetimes)
profiles = st.builds(
    BusinessProfileOut,
    id=uuids,
    business_id=uuids,
    name=nonempty_texts,
    description=opt_texts,
    audience=text_lists,
    topics=text_lists,
    trusted_sources=text_lists,
    voice_samples=text_lists,
    hard_rules=text_lists,
    created_at=datetimes,
    updated_at=datetimes,
)
profile_ins = st.builds(
    UpdateProfileIn,
    name=nonempty_texts,
    description=opt_texts,
    audience=text_lists,
    topics=text_lists,
    trusted_sources=text_lists,
    voice_samples=text_lists,
    hard_rules=text_lists,
)
captures = st.builds(
    CaptureOut,
    id=uuids,
    business_id=uuids,
    source_type=texts,
    content=texts,
    classification=texts,
    created_at=datetimes,
)
nebius_logs = st.builds(
    NebiusCallLogOut,
    id=uuids,
    business_id=uuids,
    model_id=texts,
    input_tokens=small_ints,
    output_tokens=small_ints,
    estimated_cost=decimals,
    latency_ms=small_ints,
    purpose=texts,
    created_at=datetimes,
)
retained = st.builds(RetainedClaim, text=texts, source_capture_id=uuids)

ALL_STRATEGIES = {
    "BusinessOut": businesses,
    "BusinessProfileOut": profiles,
    "UpdateProfileIn": profile_ins,
    "CaptureOut": captures,
    "NebiusCallLogOut": nebius_logs,
    "RetainedClaim": retained,
}


# ---------------------------------------------------------------------------
# Property
# ---------------------------------------------------------------------------


def _assert_round_trip(obj) -> None:
    for by_alias in (False, True):
        payload = obj.model_dump_json(by_alias=by_alias)
        restored = type(obj).model_validate_json(payload)
        assert restored == obj
        # Serializing again is stable.
        assert restored.model_dump_json(by_alias=by_alias) == payload


# Feature: skeleton-core, Property 7: Serialization Round-Trip
# **Validates: Requirements 13.3, 13.4**
@pytest.mark.parametrize("name", list(ALL_STRATEGIES))
def test_serialization_round_trip(name: str) -> None:
    @given(ALL_STRATEGIES[name])
    def check(obj) -> None:
        _assert_round_trip(obj)

    check()
