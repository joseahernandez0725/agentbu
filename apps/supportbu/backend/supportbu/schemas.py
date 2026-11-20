"""Request and response models of SupportBu's routes: allowlists, built field by field, never from a whole profile or hand-off row.

The bounds of a conversation request live here (Requirement 11.3), so an oversized request is refused by validation (the base's 422,
which echoes no input) before any code reads it.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

MAX_TURNS = 16
MAX_CUSTOMER_TURNS = 8
MAX_CUSTOMER_CHARS = 500
MAX_ASSISTANT_CHARS = 800
MAX_TOTAL_CHARS = 6000
MAX_CHOICES = 8
MAX_BODY_BYTES = 16 * 1024

LanguageCode = Literal["en", "es"]
ChoiceId = Annotated[str, StringConstraints(min_length=1, max_length=40, pattern=r"^[a-z0-9_:-]+$")]


class TurnIn(BaseModel):
    """One turn as the browser sends it. Its role is a claim: the server treats every turn as untrusted text."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["customer", "assistant"]
    text: str = Field(max_length=MAX_ASSISTANT_CHARS)

    @model_validator(mode="after")
    def _customer_turns_are_shorter(self) -> TurnIn:
        if self.role == "customer" and len(self.text) > MAX_CUSTOMER_CHARS:
            raise ValueError(f"a customer turn is at most {MAX_CUSTOMER_CHARS} characters")
        return self


class ConversationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: LanguageCode = "en"
    turns: list[TurnIn] = Field(default_factory=list, max_length=MAX_TURNS)
    choices: list[ChoiceId] = Field(default_factory=list, max_length=MAX_CHOICES)

    @model_validator(mode="after")
    def _bounded(self) -> ConversationIn:
        if sum(len(t.text) for t in self.turns) > MAX_TOTAL_CHARS:
            raise ValueError(f"a conversation is at most {MAX_TOTAL_CHARS} characters")
        if sum(t.role == "customer" for t in self.turns) > MAX_CUSTOMER_TURNS:
            raise ValueError(f"a conversation has at most {MAX_CUSTOMER_TURNS} customer turns")
        return self


class OptionOut(BaseModel):
    id: str
    label: str


class PreviewOut(BaseModel):
    """The card the owner would see, built in demo mode from fixed sample values."""

    summary: str
    job: str
    area: str
    when: str
    name: str
    contact: str
    language: LanguageCode
    demo: bool = True


class ConversationOut(BaseModel):
    reply: str
    language: LanguageCode
    mode: Literal["demo", "live"]
    done: bool = False
    # True: a request is with the owner. False: one was needed and could not be stored or was limited. None: not yet.
    sent: bool | None = None
    turns_left: int
    options: list[OptionOut] = Field(default_factory=list)
    preview: PreviewOut | None = None


class PublicBusinessOut(BaseModel):
    name: str
    phone: str | None = None
    website: str | None = None
    email: str | None = None
    services: list[str] = Field(default_factory=list)
    hours: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    mode: Literal["demo", "live"]
    languages: list[LanguageCode] = Field(default_factory=lambda: ["en", "es"])
    max_customer_turns: int
    max_turn_chars: int = MAX_CUSTOMER_CHARS


class OwnerRequestOut(BaseModel):
    id: UUID
    status: Literal["open", "seen", "done"]
    summary: str
    created_at: dt.datetime
    job: str | None = None
    area: str | None = None
    when: str | None = None
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    language: LanguageCode = "en"
    demo: bool = False
    incomplete: bool = False


__all__ = [
    "ConversationIn",
    "ConversationOut",
    "MAX_ASSISTANT_CHARS",
    "MAX_BODY_BYTES",
    "MAX_CHOICES",
    "MAX_CUSTOMER_CHARS",
    "MAX_CUSTOMER_TURNS",
    "MAX_TOTAL_CHARS",
    "MAX_TURNS",
    "OptionOut",
    "OwnerRequestOut",
    "PreviewOut",
    "PublicBusinessOut",
    "TurnIn",
]
