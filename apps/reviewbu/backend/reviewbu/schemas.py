"""The bodies and answers of the owner's routes. Every input forbids unknown fields; no answer carries a refused text."""
from __future__ import annotations

import datetime as dt
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Language = Literal["en", "es"]
Status = Literal["open", "seen", "done"]
REVIEW_MAX = 1500
REPLY_MAX = 900
NAME_MAX = 80


class DraftIn(BaseModel):
    """``POST /replies``: a review to answer (and, optionally, the owner's own text instead of a model draft)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    review: str = Field(min_length=1, max_length=REVIEW_MAX)
    rating: int | None = Field(default=None, ge=1, le=5)
    reviewer_name: str | None = Field(default=None, max_length=NAME_MAX)
    language: Language | None = None
    own_text: str | None = Field(default=None, min_length=1, max_length=REPLY_MAX)


class ApproveIn(BaseModel):
    """``POST /replies/{id}/approve``: the text as it is now."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=REPLY_MAX)


class ReplyOut(BaseModel):
    """One item of the owner's list. ``draft`` is present only while the item is open."""

    id: UUID
    status: Status
    summary: str
    created_at: dt.datetime
    language: Language
    rating: int | None = None
    review: str
    own: bool = False
    demo: bool = False
    draft: str | None = None


class DraftOut(BaseModel):
    """A draft stored (``drafted``, with the item) or refused (``refused``, with Rule_Names and no text)."""

    outcome: Literal["drafted", "refused"]
    language: Language
    rules: list[str] = []
    reply: ReplyOut | None = None


class ApproveOut(BaseModel):
    """An approval: the checked text to copy (``approved``) or the Rule_Names that refused it (``refused``)."""

    outcome: Literal["approved", "refused"]
    language: Language
    text: str | None = None
    rules: list[str] = []


__all__ = ["ApproveIn", "ApproveOut", "DraftIn", "DraftOut", "Language", "NAME_MAX", "REPLY_MAX", "REVIEW_MAX", "ReplyOut", "Status"]
