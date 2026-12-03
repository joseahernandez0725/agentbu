"""The model call that drafts a reply. It decides nothing: the text it returns is only a proposal for ``check_reply``.

The language is the owner's choice when given, else the model's if it is ``en`` or ``es``, else ``None`` (the caller refuses with
``language_unsupported``). The app has no language detector of its own (Question 2).
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agentbu.components.nebius import CALL_GROUP
from reviewbu.components import PURPOSE, Components
from reviewbu.prompt import ReplyModelOut, build_messages

MAX_TOKENS = 400
JUDGES_GROUP = "judges"


@dataclass(frozen=True)
class Draft:
    """The model's proposal: ``language`` is ``en``, ``es`` or ``None`` (unsupported), ``reply`` is untrusted text."""

    language: str | None
    reply: str


@contextmanager
def call_group(group: str | None) -> Iterator[None]:
    """Tag the model calls of this request with a budget group (the base reads it), and always put the old value back."""
    if group is None:
        yield
        return
    token = CALL_GROUP.set(group)
    try:
        yield
    finally:
        CALL_GROUP.reset(token)


def language_of_answer(chosen: str | None, answered: str) -> str | None:
    if chosen in ("en", "es"):
        return chosen
    folded = (answered or "").strip().lower()
    return folded if folded in ("en", "es") else None


async def draft_reply(
    components: Components,
    profile: Any,
    business_id: UUID,
    *,
    clean_review: str,
    rating: int | None,
    first_name: str | None,
    language: str | None,
) -> Draft:
    """One model call (the caller wraps the whole request in ``call_group``). A provider error, a parse error or the daily cap raise the base's errors (answered 502 or 503 by the base)."""
    messages = build_messages(profile, language, clean_review, rating, first_name)
    response = await components.client.complete(
        messages=messages,
        response_schema=ReplyModelOut,
        model_id=components.model_id,
        purpose=PURPOSE,
        business_id=business_id,
        max_tokens=MAX_TOKENS,
    )
    parsed = response.parsed
    out = parsed if isinstance(parsed, ReplyModelOut) else ReplyModelOut.model_validate(parsed)
    return Draft(language=language_of_answer(language, out.language), reply=out.reply)


__all__ = ["Draft", "JUDGES_GROUP", "MAX_TOKENS", "call_group", "draft_reply", "language_of_answer"]
