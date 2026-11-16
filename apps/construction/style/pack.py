"""Style pack for the construction industry.

Loader convention: this module exposes ``build_pack() -> StylePack``. See README.md in this folder.

Facts checked while designing this pack (November 2026):

* Instagram captions allow 2,200 characters; Facebook posts allow 63,206
  (https://sproutsocial.com/insights/social-media-character-counter/,
  https://postnext.io/blog/instagram-caption-character-limit/).
* A California contractor license number has digits only, at most eight
  (https://cslb.ca.gov/OnlineServices/CheckLicenseII/CheckLicense.aspx).
* The CSLB requires the license number in all forms of advertising
  (https://web.cslb.ca.gov/Resources/GuidesAndPublications/AdvertisingGuidelines.pdf).

The industry defines the rule (the license line on every post, by default); the business supplies the data
(``rule_data.license_number`` and ``rule_data.license_state`` in its ``profile.json``) and decides whether
the line is required at all: ``rule_data.license_line`` set to ``off`` turns it off (for example because the
license is on its profile page). The pack keeps the line as the default.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from contentbu.checks import get_check
from contentbu.style import AdvisoryRule, DeterministicCheck, Network, PromptTemplate
from contentbu.style.types import RuleDataError, RuleDataField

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

# Languages the pack supports, in its order. A business sets its default in ``default_languages`` and a request
# may name others for one post; the pack's list is what applies when neither does.
LANGUAGES: tuple[str, ...] = ("en", "es")

# The first screen is the photo upload; research can still be pasted as text.
CAPTURE_INPUTS: tuple[str, ...] = ("photo", "text")

# Generic trade words that may be capitalized in a photo description (they carry no business data).
TRADE_TERMS: frozenset[str] = frozenset(
    {"HVAC", "PVC", "CPVC", "ABS", "PEX", "GFCI", "AFCI", "LED", "ADU", "OSB", "MDF", "LVP", "DIY"}
)

# Declared by slug; resolved lazily through the check registry.
CHECK_SLUGS: tuple[str, ...] = ("length_limit", "number_coverage", "required_lines", "own_voice")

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

# The only state with a license line template today: the CSLB is a California agency.
LICENSE_LINE_TEMPLATES: dict[str, str] = {"CA": "CSLB Lic. #{number}"}

# ``rule_data.license_line``: absent or "on" means the line is required (the default); "off" is the owner's choice.
LICENSE_LINE_ON = "on"
LICENSE_LINE_OFF = "off"
_LICENSE_NUMBER_RE = re.compile(r"\d{1,8}")
_STATE_RE = re.compile(r"[A-Z]{2}")


def _validate_license_number(value: str) -> str | None:
    if _LICENSE_NUMBER_RE.fullmatch(value.strip()):
        return None
    return "must be digits only, at most eight (a California contractor license number)"


def _validate_license_state(value: str) -> str | None:
    if _STATE_RE.fullmatch(value.strip()):
        return None
    return "must be a two-letter state code in capitals, for example CA"


def _validate_license_line(value: str) -> str | None:
    if value.strip() in (LICENSE_LINE_ON, LICENSE_LINE_OFF):
        return None
    return 'must be "on" or "off"'


def license_line_required(rule_data: Mapping[str, str]) -> bool:
    """The line is required unless the owner set ``license_line`` to ``off``."""
    return str(rule_data.get("license_line", "")).strip() != LICENSE_LINE_OFF


RULE_DATA_FIELDS: tuple[RuleDataField, ...] = (
    RuleDataField(
        name="license_line",
        description='"on" (default) to require the license line on every post, "off" to not require it',
        validate=_validate_license_line,
        required_when=lambda rule_data: False,  # optional: absent means on
    ),
    RuleDataField(
        name="license_number",
        description="the contractor license number, digits only",
        validate=_validate_license_number,
        required_when=license_line_required,
    ),
    RuleDataField(
        name="license_state",
        description="two-letter state code of the license (only CA has a line today)",
        validate=_validate_license_state,
        required_when=license_line_required,
    ),
)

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


def hard_rules_for(rule_data: Mapping[str, str]) -> tuple[str, ...]:
    """The hard rules that apply to this business. With the license line off, its rule is not mentioned."""
    return HARD_RULES if license_line_required(rule_data) else (REAL_PROJECTS_HARD_RULE, RESEARCH_AS_ADVICE_HARD_RULE)


def required_license_lines(rule_data: Mapping[str, str]) -> tuple[str, ...]:
    """The License_Line every text must contain, or nothing when the owner turned the line off.
    Raises ``RuleDataError(field)`` when it cannot be built."""
    setting = str(rule_data.get("license_line", "")).strip()
    if setting == LICENSE_LINE_OFF:
        return ()
    if setting not in ("", LICENSE_LINE_ON):
        raise RuleDataError("license_line")
    number = str(rule_data.get("license_number", "")).strip()
    if _validate_license_number(number) is not None:
        raise RuleDataError("license_number")
    state = str(rule_data.get("license_state", "")).strip()
    template = LICENSE_LINE_TEMPLATES.get(state)
    if template is None:
        raise RuleDataError("license_state")
    return (template.format(number=number),)


def _template(name: str) -> PromptTemplate:
    return PromptTemplate((_PROMPTS / f"{name}.j2").read_text(encoding="utf-8"))


class ConstructionPack:
    slug = SLUG
    hard_rules = HARD_RULES
    languages = LANGUAGES
    first_person_words = FIRST_PERSON_WORDS
    capture_inputs = CAPTURE_INPUTS
    trade_terms = TRADE_TERMS
    rule_data_fields = RULE_DATA_FIELDS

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

    def hard_rules_for(self, rule_data: Mapping[str, str]) -> tuple[str, ...]:
        return hard_rules_for(rule_data)

    def required_lines(self, rule_data: Mapping[str, str]) -> tuple[str, ...]:
        return required_license_lines(rule_data)

    @property
    def check_slugs(self) -> tuple[str, ...]:
        return CHECK_SLUGS

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]:
        return [get_check(slug) for slug in CHECK_SLUGS]

    @property
    def advisory_rules(self) -> list[AdvisoryRule]:
        return list(ADVISORY_RULES)


def build_pack() -> ConstructionPack:
    """Entry point used by the style pack loader."""
    return ConstructionPack()
