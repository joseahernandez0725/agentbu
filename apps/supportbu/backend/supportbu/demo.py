"""Demo mode: what a visitor without the judges' code sees (Requirement 12). No model, no free text, no row.

The page sends only the ids of the options tapped so far. The reply is built from the business's public facts and fixed sentences,
and a quote request is "gathered" from fixed sample choices, ending with a preview of the card the owner would see. Every reply is
still cleared by ``guard_answer`` (demo mode: the code layer only), so even the owner's own public lines are checked for prices.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from agentbu.tools.facts import public_facts
from agentbu.tools.guard import guard_answer
from agentbu.tools.prices import fixed_sentence
from supportbu import strings
from supportbu.quote_fields import ORDER, QuoteFields, summary_of
from supportbu.schemas import OptionOut, PreviewOut

MENU: tuple[str, ...] = ("services", "hours", "contact", "price", "quote")
_SAMPLES: dict[str, tuple[str, ...]] = {
    "job": ("sample_job_1", "sample_job_2", "sample_job_3"),
    "area": ("sample_area_1", "sample_area_2", "sample_area_3"),
    "when": ("sample_when_1", "sample_when_2", "sample_when_3"),
    "name": ("sample_name",),
    "contact": ("sample_contact",),
}
_ASK = {"job": "ask_job", "area": "ask_area", "when": "ask_when", "name": "ask_name", "contact": "ask_contact"}
STEP_IDS: frozenset[str] = frozenset(f"{step}:{i}" for step, keys in _SAMPLES.items() for i in range(1, len(keys) + 1))


@dataclass(frozen=True)
class DemoReply:
    reply: str
    options: list[OptionOut]
    done: bool = False
    preview: PreviewOut | None = None
    reasons: tuple[str, ...] = field(default=())


def _menu(language: str) -> list[OptionOut]:
    return [OptionOut(id=m, label=strings.text(language, f"menu_{m}")) for m in MENU]


def _step_options(step: str, language: str) -> list[OptionOut]:
    return [OptionOut(id=f"{step}:{i}", label=strings.text(language, key)) for i, key in enumerate(_SAMPLES[step], 1)]


def _sample(choice: str, language: str) -> str:
    step, _, index = choice.partition(":")
    return strings.text(language, _SAMPLES[step][int(index) - 1])


def _list_reply(kind: str, profile: Any, language: str) -> str:
    facts = public_facts(profile)
    if kind == "services":
        items = strings.facts_in_language(facts.services, language)
        key = "list_services"
    elif kind == "hours":
        items = strings.facts_in_language(facts.hours, language)
        key = "list_hours"
    else:
        items = list(facts.business_facts.values())
        key = "list_contact"
    if not items:
        return strings.text(language, "unknown")
    reply = strings.text(language, key, items="; ".join(items))
    if kind == "services" and facts.areas:
        reply += "\n" + strings.text(language, "list_areas", items="; ".join(strings.facts_in_language(facts.areas, language)))
    return reply


def _quote_state(choices: Sequence[str], language: str) -> tuple[dict[str, str], str | None]:
    """The sample values picked after the last "quote", and the next step (None when all are picked)."""
    start = len(choices) - 1 - list(reversed(choices)).index("quote")
    picked: dict[str, str] = {}
    for choice in choices[start + 1 :]:
        if choice in STEP_IDS:
            picked[choice.partition(":")[0]] = _sample(choice, language)
    next_step = next((s for s in ORDER if s not in picked), None)
    return picked, next_step


def _build(choices: Sequence[str], profile: Any, language: str) -> DemoReply:
    known = [c for c in choices if c in MENU or c in STEP_IDS]
    name = public_facts(profile).name
    if not known:
        return DemoReply(strings.text(language, "greeting", name=name), _menu(language))
    last = known[-1]
    if "quote" in known and (last == "quote" or last in STEP_IDS):
        picked, next_step = _quote_state(known, language)
        if next_step is not None:
            return DemoReply(strings.text(language, _ASK[next_step]), _step_options(next_step, language))
        contact = picked["contact"]
        found = QuoteFields(
            job=picked["job"], area=picked["area"], when=picked["when"], name=picked["name"],
            email=contact if "@" in contact else None, phone=None if "@" in contact else contact,
        )
        preview = PreviewOut(
            summary=summary_of(found), job=picked["job"], area=picked["area"], when=picked["when"], name=picked["name"],
            contact=contact, language=strings.language_of(language),  # type: ignore[arg-type]
        )
        reply = strings.text(language, "closing") + " " + strings.text(language, "demo_done")
        return DemoReply(reply, [], done=True, preview=preview)
    if last == "price":
        reply = fixed_sentence(language) + " " + strings.text(language, "offer_quote")
        return DemoReply(reply, _menu(language))
    if last in STEP_IDS:  # a quote step with no "quote" before it: start the menu again
        return DemoReply(strings.text(language, "greeting", name=name), _menu(language))
    return DemoReply(_list_reply(last, profile, language), _menu(language))


async def demo_turn(choices: Sequence[str], profile: Any, language: str) -> DemoReply:
    """The scripted reply for the choices tapped so far, cleared by the code layer of ``guard_answer``."""
    lang = strings.language_of(language)
    built = _build(list(choices), profile, lang)
    result = await guard_answer(built.reply, language=lang, profile=profile, mode="demo")
    if result.refused:
        return DemoReply(result.text, built.options, built.done, built.preview, result.reasons)
    return built


__all__ = ["DemoReply", "MENU", "STEP_IDS", "demo_turn"]
