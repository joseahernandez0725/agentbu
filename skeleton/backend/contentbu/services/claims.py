"""Claim resolution: keep only claims whose source is a real capture (Req 8.1, 8.2)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from uuid import UUID

from contentbu.schemas import RawClaim, RetainedClaim

# Req 8.4: reason reported for every dropped claim.
UNRESOLVED_SOURCE_REASON = "unresolved source_capture_id"


def dropped_reason(claim: RawClaim) -> str:
    """Reason text for a claim returned in the `dropped` list."""
    return f"{UNRESOLVED_SOURCE_REASON}: {claim.source_capture_id!r}"


def resolve_claims(
    raw_claims: Sequence[RawClaim], valid_capture_ids: Collection[UUID]
) -> tuple[list[RetainedClaim], list[RawClaim]]:
    """Partition claims into (retained, dropped), preserving input order.

    Pure: no I/O, inputs are not mutated. A claim is dropped when its
    `source_capture_id` is unparseable as a UUID or not in `valid_capture_ids`.
    """
    retained: list[RetainedClaim] = []
    dropped: list[RawClaim] = []
    for claim in raw_claims:
        try:
            cid = UUID(claim.source_capture_id)
        except (ValueError, AttributeError, TypeError):
            dropped.append(claim)
            continue
        if cid in valid_capture_ids:
            retained.append(RetainedClaim(text=claim.text, source_capture_id=cid))
        else:
            dropped.append(claim)
    return retained, dropped
