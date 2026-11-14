"""The one place that builds the Caption, the check context and the deterministic report."""

from __future__ import annotations

from collections.abc import Mapping

from contentbu.captions import compose_caption
from contentbu.checks import DeterministicReport, RuleChecker
from contentbu.schemas import RetainedClaim
from contentbu.style.capabilities import pack_languages, pack_required_lines
from contentbu.style.types import CheckContext, Network, RuleDataError, StylePack


def run_post_checks(
    pack: StylePack,
    rule_data: Mapping[str, str],
    texts: Mapping[str, str],
    claims: list[RetainedClaim],
    network: Network,
) -> DeterministicReport:
    """Run the pack's deterministic checks over the Caption of ``texts``.

    A profile edited into an invalid state cannot crash this: when the pack cannot derive its required
    lines, the context records the field and the ``required_lines`` check fails with it.
    """
    languages = pack_languages(pack)
    lines: tuple[str, ...] = ()
    error: str | None = None
    try:
        lines = pack_required_lines(pack, rule_data)
    except RuleDataError as exc:
        error = exc.field
    context = CheckContext(dict(texts), languages, lines, error)
    return RuleChecker(pack.deterministic_checks).check(
        compose_caption(texts, languages), claims, network, context
    )
