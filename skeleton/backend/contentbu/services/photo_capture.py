"""Describe-then-submit: a photo becomes a capture through the same pipeline as every other capture.

Order (nothing before the describe step calls Nebius; a discarded photo is never stored)::

    pack accepts photos (PhotoNotAcceptedError) -> note cap (NoteTooLongError) -> sanitize (InvalidPhotoError)
    -> describe, guard, retry once, strip (``describe_honestly``)
    -> nothing usable and no note (PhotoNeedsNoteError)
    -> ``submit_capture`` with the photo attached (classify, privacy boundary, keep, idea)

On ``owner_override`` the photo is described again (the first description was never stored) and the classifier
is skipped, exactly as for a text capture. The capture's content is ``compose_photo_content(note, description)``;
its two English labels are model input, not owner-facing text.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from contentbu.components.vision import PhotoDescriber
from contentbu.media.images import DEFAULT_MAX_PIXELS, sanitize_photo
from contentbu.origin import CaptureOrigin
from contentbu.schemas import CaptureSubmitOut
from contentbu.services.capture import CaptureDeps, MediaAttachment, submit_capture
from contentbu.services.photo_guard import describe_honestly
from contentbu.style.capabilities import pack_capture_inputs, pack_trade_terms
from contentbu.style.types import StylePack

DEFAULT_NOTE_MAX_CHARS = 2000


class PhotoNotAcceptedError(ValueError):
    """The business's style pack has no photo input (maps to 422 ``photo_not_accepted``)."""

    def __init__(self) -> None:
        super().__init__("This app does not take photos.")


class NoteTooLongError(ValueError):
    """The note is above the cap (maps to 422 ``note_too_long``)."""

    def __init__(self, max_chars: int) -> None:
        super().__init__(f"The note is too long (the limit is {max_chars} characters).")
        self.max_chars = max_chars


class PhotoNeedsNoteError(ValueError):
    """Nothing usable could be said about the photo and there is no note (maps to 422 ``photo_needs_note``)."""

    def __init__(self) -> None:
        super().__init__("We could not describe this photo. Add a short note about the job and try again.")


@dataclass(frozen=True)
class PhotoCaptureDeps:
    capture: CaptureDeps
    describer: PhotoDescriber
    style_pack: StylePack
    max_note_chars: int = DEFAULT_NOTE_MAX_CHARS
    max_pixels: int = DEFAULT_MAX_PIXELS


def compose_photo_content(note: str, description: str) -> str:
    parts = []
    if note:
        parts.append(f"Owner's note: {note}")
    if description:
        parts.append(f"What the photo shows: {description}")
    return "\n\n".join(parts)


def ensure_accepts_photos(pack: StylePack) -> None:
    if "photo" not in pack_capture_inputs(pack):
        raise PhotoNotAcceptedError()


async def submit_photo_capture(
    deps: PhotoCaptureDeps,
    business_id: UUID,
    raw: bytes,
    note: str = "",
    owner_override: bool = False,
) -> CaptureSubmitOut:
    ensure_accepts_photos(deps.style_pack)
    note = note.strip()
    if len(note) > deps.max_note_chars:
        raise NoteTooLongError(deps.max_note_chars)
    photo = sanitize_photo(raw, max_pixels=deps.max_pixels)
    description = await describe_honestly(
        deps.describer, photo.jpeg, note, pack_trade_terms(deps.style_pack)
    )
    if not description and not note:
        raise PhotoNeedsNoteError()
    return await submit_capture(
        deps.capture,
        business_id,
        compose_photo_content(note, description),
        owner_override,
        CaptureOrigin(source_type="manual"),
        media=MediaAttachment(jpeg=photo.jpeg, owner_note=note, photo_description=description),
    )


__all__ = [
    "NoteTooLongError",
    "PhotoCaptureDeps",
    "PhotoNeedsNoteError",
    "PhotoNotAcceptedError",
    "compose_photo_content",
    "ensure_accepts_photos",
    "submit_photo_capture",
]
