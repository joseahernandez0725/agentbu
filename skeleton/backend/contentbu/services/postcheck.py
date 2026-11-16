"""The one place that builds the Caption, the check context and the deterministic report."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from contentbu.captions import compose_caption
from contentbu.checks import DeterministicReport, RuleChecker
from contentbu.checks.non_empty_text import NonEmptyTextCheck
from contentbu.schemas import RetainedClaim
from contentbu.style.capabilities import pack_first_person_words, pack_required_lines
from contentbu.style.types import CheckContext, Network, RuleDataError, StylePack


def run_post_checks(
    pack: StylePack,
    rule_data: Mapping[str, str],
    texts: Mapping[str, str],
    claims: list[RetainedClaim],
    network: Network,
    business_facts: Sequence[str] = (),
) -> DeterministicReport:
    """Run the pack's deterministic checks over the Caption of ``texts``.

    The post's languages are the keys of ``texts``, in order: a post keeps the languages it was generated
    with, whatever the pack supports today. ``business_facts`` are the business's stored contact facts;
    ``number_coverage`` ignores an exact occurrence of each.

    A profile edited into an invalid state cannot crash this: when the pack cannot derive its required
    lines, the context records the field and the ``required_lines`` check fails with it.
    """
    languages = tuple(texts)
    lines: tuple[str, ...] = ()
    error: str | None = None
    try:
        lines = pack_required_lines(pack, rule_data)
    except RuleDataError as exc:
        error = exc.field
    context = CheckContext(
        dict(texts), languages, lines, error, tuple(business_facts), pack_first_person_words(pack)
    )
    return RuleChecker((NonEmptyTextCheck(), *pack.deterministic_checks)).check(
        compose_caption(texts, languages), claims, network, context
    )
