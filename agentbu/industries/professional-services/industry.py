"""Professional-services industry: what a business in this trade has, shared by every app.

Loader convention: this module exposes ``build_industry() -> Industry``. See README.md in this folder.
This industry declares no rule data fields, no required lines and no trade terms: the defaults apply.
"""
from __future__ import annotations

SLUG = "professional-services"

# Languages the industry supports, in its order. A business that sets no default of its own (ContaBu's profile sets
# none) writes in English, so nothing changes for it unless the owner (or one request) chooses Spanish or both.
LANGUAGES: tuple[str, ...] = ("en", "es")
DEFAULT_LANGUAGES: tuple[str, ...] = ("en",)


class ProfessionalServicesIndustry:
    slug = SLUG
    languages = LANGUAGES
    default_languages = DEFAULT_LANGUAGES


def build_industry() -> ProfessionalServicesIndustry:
    """Entry point used by the industry loader."""
    return ProfessionalServicesIndustry()
