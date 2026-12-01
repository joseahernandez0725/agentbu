"""Nebius-backed ``Generator`` (task 5.5, Requirements 5.2, 7.1-7.4, 8.1).

Like ``NebiusClassifier``, the ``business_id`` needed for call logging is bound at
construction (one instance per business/request). The style pack arrives per call,
as the ``Generator`` Protocol defines.

Honesty: every capture's real id is placed in the prompt so claims can cite it.
Claim ids are returned verbatim; resolution happens later in the pipeline.
Each capture is passed with its real origin (``source_url``, ``source_title``,
``origin_app``), whether it is ``verified`` and its ``kind`` (a search query is a topic,
not a source). Today's date in the business time zone is passed too.

Client errors propagate unchanged. Owner content is only placed in the prompt;
it is never logged here.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from uuid import UUID

from agentbu.components.nebius import NebiusClient
from agentbu.config import Settings
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import GenerationMemory, IdeaOut, RawPost
from agentbu.origin import is_own_material, is_search_query_origin
from agentbu.style.capabilities import pack_hard_rules, pack_required_lines, resolve_post_languages
from agentbu.style.types import Network, RuleDataError
from contentbu.pack import StylePack
from agentbu.timeutil import today_in

GENERATION_PURPOSE = "generation"

# Sent with every business's hard rules, whatever the industry. The "no_offer" and "never_a_price" checks enforce the
# first one after the answer; the second one is only asked of the model (no check can compare versions of a claim).
UNIVERSAL_HARD_RULES: tuple[str, ...] = (
    "Never add an offer, a promotion, a discount, anything \"free\" (a free estimate, a free quote, a free visit) or a "
    "price. A call to action may only invite the reader to contact the business.",
    "Every language version must keep each claim's numbers and units exactly as the claim states them: never reword "
    "a figure such as \"10 drips per minute\" into something vaguer.",
)


def multi_language_schema(languages: tuple[str, ...]) -> dict[str, object]:
    """JSON schema of a post with one required text per language, plus the claims.

    The texts deliberately carry no ``minLength`` and no ``pattern``. Verified with real Nebius calls
    (``scripts/newline_check.py``): with either constraint the provider's guided decoding stops the model from writing
    ``\\n`` inside a string, so every line break and bullet separator came back as spaces. Without them the same request
    returns real line breaks. A blank text is rejected after the answer instead (``normalize_raw_post`` raises
    ``GeneratorOutputError``, and the ``non_empty_text`` check blocks any blank post that reaches storage another way).
    """
    return {
        "title": "RawPostTexts",
        "type": "object",
        "properties": {
            "texts": {
                "type": "object",
                "properties": {lang: {"type": "string"} for lang in languages},
                "required": list(languages),
                "additionalProperties": False,
            },
            "claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "source_capture_id": {"type": "string"},
                    },
                    "required": ["text", "source_capture_id"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["texts", "claims"],
        "additionalProperties": False,
    }


class NebiusGenerator:
    def __init__(
        self,
        client: NebiusClient,
        settings: Settings,
        *,
        business_id: UUID,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> None:
        self._clock = clock or (lambda: dt.datetime.now(dt.UTC))
        self._client = client
        self._model_id = settings.NEBIUS_TEXT_MODEL
        self._business_id = business_id

    async def generate(
        self,
        idea: IdeaOut,
        captures: list[CaptureOut],
        profile: BusinessProfileOut,
        memory: GenerationMemory,
        network: Network,
        style_pack: StylePack,
        *,
        languages: Sequence[str] | None = None,
    ) -> RawPost:
        # Industry rules first (the pack may drop one the owner turned off), then the business's own.
        hard_rules = list(
            dict.fromkeys(
                [*pack_hard_rules(style_pack, profile.rule_data), *profile.hard_rules, *UNIVERSAL_HARD_RULES]
            )
        )
        # The post's languages: the caller's, else the business's default, else the pack's.
        languages = resolve_post_languages(style_pack, languages, profile.default_languages)
        try:
            required_lines = list(pack_required_lines(style_pack, profile.rule_data))
        except RuleDataError:
            # Invalid rule data: the required_lines check will block the post and name the field.
            required_lines = []
        prompt = style_pack.generation_prompt.render(
            business_name=profile.name,
            description=profile.description or "",
            audience=list(profile.audience),
            voice_samples=list(profile.voice_samples),
            owner_edits=[
                {"original": e.previous_text, "edited": e.new_text, "language": e.language}
                for e in memory.owner_edits
            ],
            rejected_ideas=list(memory.rejected_ideas),
            idea_title=idea.title,
            idea_summary=idea.summary,
            captures=[
                {
                    "id": str(c.id),
                    "content": c.content,
                    "source_url": c.source_url,
                    "source_title": c.source_title,
                    "origin_app": c.origin_app,
                    "verified": c.verified,
                    # The owner's own material (a photo, or a note with no link): the only source for what the owner did.
                    "own": is_own_material(c.media_type, c.source_type, bool(c.source_url) or bool(c.sources)),
                    # Photo captures: the owner's note and the filtered description (empty for text).
                    "media_type": c.media_type,
                    "owner_note": c.owner_note,
                    "photo_description": c.photo_description,
                    "kind": (
                        "search_query"
                        if is_search_query_origin(c.source_type, c.origin_app)
                        else "research"
                    ),
                }
                for c in captures
            ],
            today=today_in(profile.timezone, self._clock()),
            network_name=network.display_name,
            max_length=network.max_length,
            hard_rules=hard_rules,
            languages=list(languages),
            required_lines=required_lines,
            # The only contact details a post may use, exactly as stored.
            business_facts=profile.business_facts.as_dict(),
            owner_language=profile.owner_language,
        )
        response = await self._client.complete(
            messages=[{"role": "user", "content": prompt}],
            # One required, non-empty text per requested language, also when there is only one.
            response_schema=multi_language_schema(languages),
            model_id=self._model_id,
            purpose=GENERATION_PURPOSE,
            business_id=self._business_id,
        )
        parsed = response.parsed
        return parsed if isinstance(parsed, RawPost) else RawPost.model_validate(parsed)


__all__ = ["GENERATION_PURPOSE", "UNIVERSAL_HARD_RULES", "NebiusGenerator"]
