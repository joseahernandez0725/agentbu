"""Style pack for the professional-services industry.

Loader convention: this module exposes ``build_pack() -> StylePack``.
See README.md in this folder.
"""

from __future__ import annotations

from pathlib import Path

from contentbu.checks import get_check
from contentbu.style import AdvisoryRule, DeterministicCheck, Network, PromptTemplate

_PROMPTS = Path(__file__).parent / "prompts"

SLUG = "professional-services"

# Publishing data, from each network's official documentation (checked 15 Nov 2026, publishing spec design.md):
# * X documents the Post web intent: https://x.com/intent/tweet takes a ``text`` parameter
#   (https://docs.x.com/x-for-websites/post-button/guides/web-intent).
# * LinkedIn documents no way to prefill text on the web (its share plugin takes a URL only), so the owner pastes.
NETWORKS: dict[str, Network] = {
    "x": Network(
        slug="x",
        max_length=280,
        display_name="X",
        open_url="https://x.com/intent/tweet",
        text_param="text",
        post_domains=("x.com", "twitter.com"),
    ),
    "linkedin": Network(
        slug="linkedin",
        max_length=3000,
        display_name="LinkedIn",
        open_url="https://www.linkedin.com/feed/",
        post_domains=("linkedin.com", "lnkd.in"),
    ),
}

# Languages the pack supports, in its order. A business that sets no default of its own (ContaBu's profile sets
# none) writes in English, so nothing changes for it unless the owner (or one request) chooses Spanish or both.
LANGUAGES: tuple[str, ...] = ("en", "es")
DEFAULT_LANGUAGES: tuple[str, ...] = ("en",)

# Declared by slug; resolved lazily through the check registry.
CHECK_SLUGS: tuple[str, ...] = ("length_limit", "number_coverage")

ADVISORY_RULES: tuple[AdvisoryRule, ...] = (
    AdvisoryRule(
        slug="no_personalized_tax_advice",
        description="The post must not give personalized tax advice.",
        prompt_instruction=(
            "Flag the post if it tells a specific reader or business what to do with their own taxes "
            "(for example 'you should deduct X' or 'file as an S corp'). General explanations of a rule, "
            "ending with a pointer to a tax professional for the reader's own case, are fine. Apply the rule to every "
            "language of the post: in Spanish, for example, 'debe deducir X' or 'presente como S corp' is the same "
            "violation."
        ),
    ),
)

# Hard rules of the industry (the business supplies any data they need).
HARD_RULES: tuple[str, ...] = (
    "No personalized tax advice: explain the rule and tell readers to check their own case with a tax professional, "
    "in every language of the post.",
    "Every number cites its source, and each language of the post carries the same numbers.",
)


def _template(name: str) -> PromptTemplate:
    return PromptTemplate((_PROMPTS / f"{name}.j2").read_text(encoding="utf-8"))


class ProfessionalServicesPack:
    slug = SLUG
    hard_rules = HARD_RULES
    languages = LANGUAGES
    default_languages = DEFAULT_LANGUAGES

    def __init__(self) -> None:
        self.generation_prompt = _template("generation")
        self.idea_prompt = _template("idea")
        self.classification_prompt = _template("classification")
        self.review_prompt = _template("review")

    def network(self, slug: str) -> Network:
        try:
            return NETWORKS[slug]
        except KeyError:
            raise KeyError(f"Unknown network {slug!r} for style pack {SLUG!r}") from None

    def networks(self) -> dict[str, Network]:
        return dict(NETWORKS)

    @property
    def check_slugs(self) -> tuple[str, ...]:
        return CHECK_SLUGS

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]:
        return [get_check(slug) for slug in CHECK_SLUGS]

    @property
    def advisory_rules(self) -> list[AdvisoryRule]:
        return list(ADVISORY_RULES)


def build_pack() -> ProfessionalServicesPack:
    """Entry point used by the style pack loader."""
    return ProfessionalServicesPack()
