"""Capture submission service (the privacy boundary of the pipeline).

Flow for a manual capture::

    profile -> BusinessContext (topics + audience only)
    owner_override=False: classify -> personal? count++ and STOP (nothing stored)
    owner_override=True : classifier is never called (explicit owner consent)
    store capture (manual, business_relevant) -> generate idea -> store idea (new)

Discarded_Counter semantics (Req 3.7): the counter is incremented exactly once,
at the original *personal classification*. If the owner then overrides, the
resubmission (``owner_override=True``) skips the classifier and does NOT touch
the counter, so the discard stays counted and the capture is stored once.
Override is for manual captures only; this service only creates ``manual``
captures, and passive sources never get an override option.

Channels (capture spec): ``origin`` says where the capture came from (``manual``, ``mcp``,
``extension``) and carries its source links. The owner override exists for ``manual``
captures only; this service enforces that itself (``OverrideNotAllowedError``), so no
caller can bypass it. A discarded capture stores and returns no origin field, URL, title
or content. ``verified`` is computed from the origin (see ``agentbu.origin``).

Idea honesty: whatever the channel, an idea may only contain numbers found in its capture
(``idea_guard``). One retry names the invented numbers; after a second failure the idea is
built from the capture's first line.

Photos: ``media`` carries a sanitized photo, the owner's note and the filtered
description. The order is unchanged up to the keep decision; a discarded photo is never stored. A kept photo
is written by ``repo.add_capture`` in the capture's own transaction (a failed commit leaves neither), and the
idea is drafted with ``kind="photo"``.

Failure semantics: the owner's capture is never lost. The capture is committed
before the idea is generated; if the idea generator raises (e.g. a Nebius
error) the error propagates, the capture stays stored and no idea is created.
An idea is never created without its capture. The classifier is called before
anything is persisted, so a classifier failure leaves no trace at all.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from uuid import UUID

from contentbu.components.protocols import (
    BusinessContext,
    Classification,
    Classifier,
    IdeaGenerator,
)
from agentbu.origin import (
    DEFAULT_MAX_CONTENT_CHARS,
    DEFAULT_MAX_SOURCES,
    CaptureOrigin,
    OverrideNotAllowedError,
    check_content_size,
    compute_verified,
    is_search_query,
    normalize_origin,
)
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import CaptureSubmitOut, IdeaOut
from contentbu.services.idea_guard import fallback_idea, invented_numbers


CAPTURE_STORED_ATTR = "capture_stored"


def capture_was_stored(exc: BaseException) -> bool:
    """True when ``exc`` was raised after the capture had been written (the idea step failed)."""
    return bool(getattr(exc, CAPTURE_STORED_ATTR, False))


@dataclass(frozen=True)
class MediaAttachment:
    """A photo that goes with a capture. ``jpeg`` is the sanitized image (no metadata)."""

    jpeg: bytes = field(repr=False)
    owner_note: str = ""
    photo_description: str = ""
    media_type: str = "photo"


@dataclass(frozen=True)
class CaptureDeps:
    """Explicit dependencies of :func:`submit_capture` (inject fakes in tests)."""

    repository: ContentRepository
    classifier: Classifier
    idea_generator: IdeaGenerator
    max_content_chars: int = DEFAULT_MAX_CONTENT_CHARS
    max_sources: int = DEFAULT_MAX_SOURCES


async def submit_capture(
    deps: CaptureDeps,
    business_id: UUID,
    content: str,
    owner_override: bool = False,
    origin: CaptureOrigin = CaptureOrigin(),
    *,
    now: dt.datetime | None = None,
    media: MediaAttachment | None = None,
) -> CaptureSubmitOut:
    # Cheap, deterministic refusals first: nothing below runs (no Nebius, no write).
    if owner_override and origin.source_type != "manual":
        raise OverrideNotAllowedError()
    check_content_size(content, deps.max_content_chars)
    received = now or dt.datetime.now(dt.UTC)
    origin = normalize_origin(origin, received, max_sources=deps.max_sources)

    repo = deps.repository
    profile = BusinessProfileOut.model_validate(await repo.get_profile(business_id))
    context = BusinessContext.from_profile(profile)

    if not owner_override:
        classification = await deps.classifier.classify(content, context)
        if classification is Classification.PERSONAL:
            # Privacy boundary: no capture, no content, no URL, no title, no idea.
            count = await repo.increment_discarded(business_id)
            return CaptureSubmitOut(
                discarded_count=count,
                override_available=origin.source_type == "manual",
            )

    capture = await repo.add_capture(
        business_id,
        CaptureInput(
            content=content,
            source_type=origin.source_type,
            classification=Classification.BUSINESS_RELEVANT.value,
            source_url=origin.source_url,
            source_title=origin.source_title,
            origin_app=origin.origin_app,
            captured_at=origin.captured_at,
            sources=tuple({"url": s.url, "title": s.title} for s in origin.sources),
            verified=compute_verified(origin),
            media_type=media.media_type if media else "",
            owner_note=media.owner_note if media else "",
            photo_description=media.photo_description if media else "",
            photo_jpeg=media.jpeg if media else None,
        ),
    )
    try:
        return await _create_idea(
            deps, business_id, content, origin, context, capture, photo=media is not None
        )
    except Exception as exc:
        # The owner's capture is kept (see the module docstring); tell callers it was stored.
        setattr(exc, CAPTURE_STORED_ATTR, True)
        raise


async def _create_idea(
    deps: CaptureDeps,
    business_id: UUID,
    content: str,
    origin: CaptureOrigin,
    context: BusinessContext,
    capture,
    *,
    photo: bool = False,
) -> CaptureSubmitOut:
    repo = deps.repository
    capture_out = CaptureOut.model_validate(capture)

    kind = "photo" if photo else "search_query" if is_search_query(origin) else "research"
    # Numbers an idea may contain: those the owner (or the model that researched) wrote.
    allowed = [content, origin.source_title, *(s.title for s in origin.sources)]
    drafted = await deps.idea_generator.generate(capture_out, context, kind=kind)
    invented = invented_numbers(drafted, allowed)
    if invented:
        drafted = await deps.idea_generator.generate(
            capture_out, context, kind=kind, avoid_numbers=tuple(invented)
        )
        if invented_numbers(drafted, allowed):
            drafted = fallback_idea(content, search_query=kind == "search_query")

    idea = await repo.add_idea(
        business_id,
        IdeaInput(
            title=drafted.title,
            summary=drafted.summary,
            capture_ids=(capture.id,),
            status="new",
        ),
    )
    return CaptureSubmitOut(idea=IdeaOut.model_validate(idea))


__all__ = ["CAPTURE_STORED_ATTR", "CaptureDeps", "MediaAttachment", "capture_was_stored", "submit_capture"]
