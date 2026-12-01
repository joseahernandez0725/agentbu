"""NoOfferCheck: a text must not make a commercial offer or promotion (code, English and Spanish).

Any app can turn it on by declaring the slug ``no_offer``. It ignores the network and the claims. Phrases are narrow on
purpose ("free estimate", not "free"), so "feel free", "free time", "leak-free" and "sin goteo" pass. The text is
normalized first (lower case, accents removed). The check fails with the rules that matched, never with the text.
Generic: it knows no industry and no app.
"""
from __future__ import annotations

import re

from agentbu.checks.registry import register_check
from agentbu.schemas import RetainedClaim
from agentbu.style.types import CheckResult, Network
from agentbu.tools.normalize import normalize

# (rule name, pattern on normalized text). Word boundaries keep "freed" or "discounted prices" style slips narrow.
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern))
    for name, pattern in (
        ("free_service", r"\bfree[ -](?:estimates?|quotes?|inspections?|consultations?|visits?|assessments?|checks?)\b"),
        ("free_of_charge", r"\bfree of charge\b"),
        ("no_charge", r"\bno charge\b"),
        ("no_cost", r"\bat no cost\b"),
        ("no_obligation", r"\bno obligation\b"),
        ("discount", r"\bdiscounts?\b"),
        ("percent_off", r"%\s*off\b"),
        ("coupon", r"\bcoupons?\b"),
        ("promotion", r"\bpromos?\b|\bpromotions?\b"),
        ("special_offer", r"\bspecial offers?\b"),
        ("limited_time", r"\blimited time\b"),
        ("gratis", r"\bgratis\b|\bgratuit[oa]s?\b"),
        ("sin_costo", r"\bsin costo\b"),
        ("sin_cargo", r"\bsin cargo\b"),
        ("sin_compromiso", r"\bsin compromiso\b"),
        ("descuento", r"\bdescuentos?\b"),
        ("percent_descuento", r"%\s*de descuento\b"),
        ("cupon", r"\bcupon(?:es)?\b"),
        ("promocion", r"\bpromocion(?:es)?\b"),
        ("oferta_especial", r"\bofertas? especial(?:es)?\b"),
    )
)


def find_offers(text: str) -> list[str]:
    """Names of the rules that match the text (sorted, no repeats). Never the matched text."""
    folded = normalize(text)
    return sorted({name for name, pattern in _RULES if pattern.search(folded)})


class NoOfferCheck:
    slug = "no_offer"

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult:
        rules = find_offers(post_text)
        if not rules:
            return CheckResult(self.slug, passed=True)
        return CheckResult(
            self.slug,
            passed=False,
            reason="The text makes an offer or promotion that the owner did not provide.",
            data={"rules": rules, "count": len(rules)},
        )


register_check(NoOfferCheck.slug, NoOfferCheck)
