"""Construction industry: what a business in this trade has, shared by every app.

Loader convention: this module exposes ``build_industry() -> Industry``. See README.md in this folder.

Facts checked while designing this industry (November 2026):

* A California contractor license number has digits only, at most eight
  (https://cslb.ca.gov/OnlineServices/CheckLicenseII/CheckLicense.aspx).
* The CSLB requires the license number in all forms of advertising
  (https://web.cslb.ca.gov/Resources/GuidesAndPublications/AdvertisingGuidelines.pdf).

The industry defines the rule (the license line on every post, by default); the business supplies the data
(``rule_data.license_number`` and ``rule_data.license_state`` in its ``profile.json``) and decides whether
the line is required at all: ``rule_data.license_line`` set to ``off`` turns it off (for example because the
license is on its profile page). The industry keeps the line as the default.
"""
from __future__ import annotations

import re
from collections.abc import Mapping

from agentbu.style.types import RuleDataError, RuleDataField

SLUG = "construction"

# Languages the industry supports, in its order. A business sets its default in ``default_languages`` and a request
# may name others for one post; the industry's list is what applies when neither does.
LANGUAGES: tuple[str, ...] = ("en", "es")

# Generic trade words that may be capitalized in a photo description (they carry no business data).
TRADE_TERMS: frozenset[str] = frozenset(
    {"HVAC", "PVC", "CPVC", "ABS", "PEX", "GFCI", "AFCI", "LED", "ADU", "OSB", "MDF", "LVP", "DIY"}
)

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


class ConstructionIndustry:
    slug = SLUG
    languages = LANGUAGES
    trade_terms = TRADE_TERMS
    rule_data_fields = RULE_DATA_FIELDS
    license_line_required = staticmethod(license_line_required)

    def required_lines(self, rule_data: Mapping[str, str]) -> tuple[str, ...]:
        return required_license_lines(rule_data)


def build_industry() -> ConstructionIndustry:
    """Entry point used by the industry loader."""
    return ConstructionIndustry()
