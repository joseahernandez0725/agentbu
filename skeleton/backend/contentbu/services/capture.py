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

Failure semantics: the owner's capture is never lost. The capture is committed
before the idea is generated; if the idea generator raises (e.g. a Nebius
error) the error propagates, the capture stays stored and no idea is created.
An idea is never created without its capture. The classifier is called before
anything is persisted, so a classifier failure leaves no trace at all.
"""

from __future__ import annotations

from dataclasses import dataclass

from contentbu.components.protocols import (
    BusinessContext,
    Classification,
    Classifier,
    IdeaGenerator,
)
from contentbu.repository import CaptureInput, IdeaInput, MemoryRepository
from contentbu.schemas import (
    BusinessProfileOut,
    CaptureOut,
    CaptureSubmitOut,
    IdeaOut,
)
from uuid import UUID


@dataclass(frozen=True)
class CaptureDeps:
    """Explicit dependencies of :func:`submit_capture` (inject fakes in tests)."""

    repository: MemoryRepository
    classifier: Classifier
    idea_generator: IdeaGenerator


async def submit_capture(
    deps: CaptureDeps,
    business_id: UUID,
    content: str,
    owner_override: bool = False,
) -> CaptureSubmitOut:
    repo = deps.repository
    profile = BusinessProfileOut.model_validate(await repo.get_profile(business_id))
    context = BusinessContext.from_profile(profile)

    if not owner_override:
        classification = await deps.classifier.classify(content, context)
        if classification is Classification.PERSONAL:
            # Privacy boundary: no capture, no content, no idea.
            count = await repo.increment_discarded(business_id)
            return CaptureSubmitOut(discarded_count=count, override_available=True)

    capture = await repo.add_capture(
        business_id,
        CaptureInput(
            content=content,
            source_type="manual",
            classification=Classification.BUSINESS_RELEVANT.value,
        ),
    )
    capture_out = CaptureOut.model_validate(capture)
    drafted = await deps.idea_generator.generate(capture_out, context)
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


__all__ = ["CaptureDeps", "submit_capture"]
