"""ContentBu style pack for the construction industry.

Loader convention: this module exposes ``build_pack(industry) -> StylePack``. The industry half (rule data fields, the
license line, languages, trade terms) is in ``agentbu/industries/construction/industry.py``. See README.md in this
folder.

Facts checked while designing this pack (November 2026):

* Instagram captions allow 2,200 characters; Facebook posts allow 63,206
  (https://sproutsocial.com/insights/social-media-character-counter/,
  https://postnext.io/blog/instagram-caption-character-limit/).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from agentbu.checks import get_check
from agentbu.style import AdvisoryRule, DeterministicCheck, Industry, Network, PromptTemplate

_PROMPTS = Path(__file__).parent / "prompts"

SLUG = "construction"

# Publishing data, from each network's official documentation (checked 15 Nov 2026, publishing spec design.md):
# * Instagram documents no web composer and no caption parameter (Sharing to Feed passes media only); the universal link
#   https://www.instagram.com opens the app on a phone.
# * Facebook's Share dialog takes a link and an app id, no free text.
# Neither prefills text, so the owner pastes the Caption that "Copy caption" put on the clipboard.
NETWORKS: dict[str, Network] = {
    "instagram": Network(
        slug="instagram",
        max_length=2200,
        display_name="Instagram",
        open_url="https://www.instagram.com/",
        post_domains=("instagram.com", "instagr.am"),
    ),
    "facebook": Network(
        slug="facebook",
        max_length=63206,
        display_name="Facebook",
        open_url="https://www.facebook.com/",
        post_domains=("facebook.com", "fb.com", "fb.watch"),
    ),
}

# The first screen is the photo upload; research can still be pasted as text.
CAPTURE_INPUTS: tuple[str, ...] = ("photo", "text")

# Declared by slug; resolved lazily through the check registry.
CHECK_SLUGS: tuple[str, ...] = (
    "length_limit",
    "number_coverage",
    "required_lines",
    "own_voice",
    "never_a_price",
    "no_offer",
)

# Words that make a sentence speak as the owner, per language (the generic ``own_voice`` check reads them). A claim
# with one of these words must cite the owner's own capture (a photo, a note, a manual capture with no link), never
# research. Whole words, case-insensitive. Spanish lists the verb forms the owner's work is told in.
FIRST_PERSON_WORDS: dict[str, tuple[str, ...]] = {
    "en": ("we", "we're", "we've", "we'll", "our", "ours", "ourselves", "us", "i", "i'm", "i've", "my", "mine", "me"),
    "es": (
        "nosotros", "nosotras", "nuestro", "nuestra", "nuestros", "nuestras", "nos", "yo", "mi", "mis", "mío", "mía",
        "hicimos", "hemos", "usamos", "instalamos", "construimos", "colamos", "vaciamos", "terminamos", "reparamos",
        "cambiamos", "pusimos", "colocamos", "levantamos", "remodelamos", "trabajamos", "reemplazamos", "sellamos",
        "pintamos", "armamos", "diseñamos", "excavamos", "demolimos", "agregamos", "añadimos", "dejamos", "revisamos",
        "hice", "usé", "instalé", "construí", "terminé", "reparé", "cambié", "puse", "coloqué",
    ),
}

ADVISORY_RULES: tuple[AdvisoryRule, ...] = (
    AdvisoryRule(
        slug="real_projects_only",
        description="The post must describe only real projects the owner captured.",
        prompt_instruction=(
            "Flag the post if it places the photographed job in a location, for a client, or with a brand "
            "that the captured material does not state, or describes a project the owner did not capture."
        ),
    ),
    AdvisoryRule(
        slug="no_unsourced_claims_about_work_or_prices",
        description="The post must not claim work done, clients or prices the owner did not capture.",
        prompt_instruction=(
            "Flag the post if it states a price, a client name, a result or a piece of work that is not in "
            "the captured material."
        ),
    ),
)

ADVISORY_RULES = (
    *ADVISORY_RULES,
    AdvisoryRule(
        slug="research_not_presented_as_own_work",
        description="General research must not be presented as work the owner did.",
        prompt_instruction=(
            "Flag the post if any sentence says or suggests that the owner did, built, installed or used something "
            "(in any wording, with or without words like we, our, nosotros) when that fact appears only in research "
            "material and not in the owner's photo, note or own text. General advice such as \"a wall on a slope "
            "needs drainage\" is fine."
        ),
    ),
)
# Hard rules of the industry (the business supplies any data they need).
LICENSE_HARD_RULE = "Every post shows the contractor license line exactly as given, in every language of the post."
RESEARCH_AS_ADVICE_HARD_RULE = (
    "Facts from research are general advice, never work the owner did. Only the owner's own photo, note or "
    "unsourced text can support a sentence about the owner's work."
)
REAL_PROJECTS_HARD_RULE = (
    "Describe only real projects the owner captured: no invented projects, clients, prices or numbers."
)
HARD_RULES: tuple[str, ...] = (LICENSE_HARD_RULE, REAL_PROJECTS_HARD_RULE, RESEARCH_AS_ADVICE_HARD_RULE)


def _template(name: str) -> PromptTemplate:
    return PromptTemplate((_PROMPTS / f"{name}.j2").read_text(encoding="utf-8"))


class ConstructionPack:
    slug = SLUG
    hard_rules = HARD_RULES
    first_person_words = FIRST_PERSON_WORDS
    capture_inputs = CAPTURE_INPUTS

    def __init__(self, industry: Industry) -> None:
        # The industry half: languages, rule data fields, required lines, trade terms.
        self._industry = industry
        self.languages = industry.languages
        self.trade_terms = industry.trade_terms
        self.rule_data_fields = industry.rule_data_fields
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

    def hard_rules_for(self, rule_data: Mapping[str, str]) -> tuple[str, ...]:
        """The hard rules that apply to this business. With the license line off, its rule is not mentioned."""
        if self._industry.license_line_required(rule_data):
            return HARD_RULES
        return (REAL_PROJECTS_HARD_RULE, RESEARCH_AS_ADVICE_HARD_RULE)

    def required_lines(self, rule_data: Mapping[str, str]) -> tuple[str, ...]:
        return self._industry.required_lines(rule_data)

    @property
    def check_slugs(self) -> tuple[str, ...]:
        return CHECK_SLUGS

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]:
        return [get_check(slug) for slug in CHECK_SLUGS]

    @property
    def advisory_rules(self) -> list[AdvisoryRule]:
        return list(ADVISORY_RULES)


def build_pack(industry: Industry) -> ConstructionPack:
    """Entry point used by the style pack loader."""
    return ConstructionPack(industry)
