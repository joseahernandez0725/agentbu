"""Add a source link to an existing capture (capture spec, Requirement 11.5).

The owner can fix an unverified capture by giving it a source. The links go through the
same origin rules as a new capture (``http``/``https`` only, caps). The capture becomes
verified (never a search query: a query has no facts to vouch for), and the deterministic
checks of the draft and approved posts that cite it are re-run, so a post that was blocked
only because of this capture can now be approved. The capture's content is not changed.
Everything is stored in one transaction.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from agentbu.checks import failed_checks_payload, non_compliance_reason
from agentbu.origin import (
    DEFAULT_MAX_SOURCES,
    CaptureOrigin,
    SourceLink,
    is_own_material,
    normalize_origin,
    verified_for,
)
from agentbu.repository import CaptureTrust
from contentbu.repository import ContentRepository, PostComplianceUpdate
from agentbu.schemas import CaptureOut, RetainedClaim
from contentbu.postcheck import run_post_checks
from agentbu.style.capabilities import pack_languages
from contentbu.pack import StylePack

RECHECKED_STATUSES = ("draft", "approved")


@dataclass(frozen=True)
class SourceDeps:
    repository: ContentRepository
    style_pack: StylePack
    max_sources: int = DEFAULT_MAX_SOURCES


async def add_sources(
    deps: SourceDeps,
    business_id: UUID,
    capture_id: UUID,
    links: Sequence[SourceLink],
    *,
    now: dt.datetime | None = None,
) -> CaptureOut:
    repo = deps.repository
    pack = deps.style_pack
    capture = await repo.get_capture(business_id, capture_id)  # NotFoundError: 404

    existing = [SourceLink(s["url"], s.get("title", "")) for s in capture.sources]
    known = {s.url for s in existing}
    added = [s for s in links if s.url not in known]
    merged = normalize_origin(
        CaptureOrigin(
            source_type=capture.source_type,
            source_url=capture.source_url,
            source_title=capture.source_title,
            origin_app=capture.origin_app,
            captured_at=capture.captured_at,
            sources=tuple([*existing, *added]),
        ),
        now or dt.datetime.now(dt.UTC),
        max_sources=deps.max_sources,
    )
    verified = verified_for(capture.source_type, capture.origin_app, bool(merged.sources))

    # Re-run the deterministic checks with the capture's new trust.
    trust = await repo.get_capture_trust(business_id)
    # A manual note that gains a link is research from now on; a photo stays the owner's own.
    trust[capture_id] = CaptureTrust(
        verified=verified,
        search_query=trust[capture_id].search_query,
        own=is_own_material(capture.media_type, capture.source_type, bool(merged.sources)),
    )
    updates: list[PostComplianceUpdate] = []
    profile = await repo.get_profile(business_id)
    rule_data = dict(profile.rule_data)
    facts = tuple(dict(profile.business_facts).values())
    for post in await repo.list_posts_citing_capture(business_id, capture_id, RECHECKED_STATUSES):
        try:
            network = pack.network(post.network)
        except KeyError:
            continue
        claims = [
            RetainedClaim(
                text=c.text,
                source_capture_id=c.source_capture_id,
                verified=trust[c.source_capture_id].verified if c.source_capture_id in trust else False,
                own_material=trust[c.source_capture_id].own if c.source_capture_id in trust else False,
            )
            for c in post.claims
        ]
        # The post's own languages, in its order (an older post has one text).
        texts = {t["language"]: t["text"] for t in post.texts} or {pack_languages(pack)[0]: post.post_text}
        report = run_post_checks(pack, rule_data, texts, claims, network, facts)
        updates.append(
            PostComplianceUpdate(
                post_id=post.id,
                deterministic_compliant=report.compliant,
                non_compliance_reason=non_compliance_reason(report),
                failed_checks=tuple(failed_checks_payload(report)),
            )
        )

    saved = await repo.apply_capture_sources(
        business_id,
        capture_id,
        source_url=merged.source_url,
        source_title=merged.source_title,
        sources=tuple({"url": s.url, "title": s.title} for s in merged.sources),
        verified=verified,
        post_updates=tuple(updates),
    )
    return CaptureOut.model_validate(saved)


__all__ = ["RECHECKED_STATUSES", "SourceDeps", "add_sources"]
