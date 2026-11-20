"""Claim resolution: keep only claims whose source is a real capture (Req 8.1, 8.2). (Moved from the base by the lean-base spec.)"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawClaim

# Req 8.4: reason reported for every dropped claim.
UNRESOLVED_SOURCE_REASON = "unresolved source_capture_id"
# A search query is a topic of interest, never evidence (capture spec, Requirement 12.6).
SEARCH_QUERY_REASON = "a search query is a topic, not a source"


def dropped_reason(claim: RawClaim) -> str:
    """Reason text for a claim returned in the `dropped` list."""
    return f"{UNRESOLVED_SOURCE_REASON}: {claim.source_capture_id!r}"


# Stable machine-readable codes of the two reasons (clients translate these, not the English text).
UNRESOLVED_SOURCE_CODE = "unresolved_source"
SEARCH_QUERY_CODE = "search_query"


@dataclass(frozen=True)
class DroppedWithReason:
    claim: RawClaim
    reason: str

    @property
    def code(self) -> str:
        return SEARCH_QUERY_CODE if self.reason == SEARCH_QUERY_REASON else UNRESOLVED_SOURCE_CODE


def resolve_claims_detailed(
    raw_claims: Sequence[RawClaim],
    valid_capture_ids: Collection[UUID],
    *,
    unverified_ids: Collection[UUID] = (),
    query_ids: Collection[UUID] = (),
    own_ids: Collection[UUID] | None = None,
) -> tuple[list[RetainedClaim], list[DroppedWithReason]]:
    """Like :func:`resolve_claims`, with a reason per dropped claim and trust rules.

    * unparseable or unknown ``source_capture_id`` -> dropped (``UNRESOLVED_SOURCE_REASON``);
    * a claim citing a search-query capture -> dropped (``SEARCH_QUERY_REASON``): a query
      is a topic of interest, never evidence;
    * a claim citing an unverified capture is retained with ``verified=False``, so its
      numbers do not count as covered (capture spec, Requirement 11);
    * ``own_ids`` are the captures that are the owner's own material; a claim citing any other capture is retained with
      ``own_material=False`` (``None``: no trust data, every claim counts as the owner's own).

    Pure: no I/O, inputs are not mutated, input order is preserved.
    """
    retained: list[RetainedClaim] = []
    dropped: list[DroppedWithReason] = []
    for claim in raw_claims:
        try:
            cid = UUID(claim.source_capture_id)
        except (ValueError, AttributeError, TypeError):
            dropped.append(DroppedWithReason(claim, dropped_reason(claim)))
            continue
        if cid not in valid_capture_ids:
            dropped.append(DroppedWithReason(claim, dropped_reason(claim)))
        elif cid in query_ids:
            dropped.append(DroppedWithReason(claim, SEARCH_QUERY_REASON))
        else:
            retained.append(
                RetainedClaim(
                    text=claim.text,
                    source_capture_id=cid,
                    verified=cid not in unverified_ids,
                    own_material=own_ids is None or cid in own_ids,
                )
            )
    return retained, dropped


def resolve_claims(
    raw_claims: Sequence[RawClaim], valid_capture_ids: Collection[UUID]
) -> tuple[list[RetainedClaim], list[RawClaim]]:
    """Partition claims into (retained, dropped), preserving input order.

    Pure: no I/O, inputs are not mutated. A claim is dropped when its
    `source_capture_id` is unparseable as a UUID or not in `valid_capture_ids`.
    """
    retained, dropped = resolve_claims_detailed(raw_claims, valid_capture_ids)
    return retained, [d.claim for d in dropped]
