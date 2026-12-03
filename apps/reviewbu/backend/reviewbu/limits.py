"""ReviewBu's limits: the base ``AppLimits`` plus how many drafts one business may ask for per hour, how many drafts may wait, and the
bounds of the texts.

Every field has a default and no setting of its own: the values are the spec's (Requirements 4, 8, 11), and a test passes others.
"""
from __future__ import annotations

from dataclasses import dataclass

from agentbu.config import Settings
from agentbu.limits import AppLimits


@dataclass(frozen=True)
class ReviewBuLimits(AppLimits):
    # Model draft attempts per business per sliding hour (Requirement 11.1). An owner's own text takes no slot.
    drafts_per_hour: int = 10
    # Drafts waiting (status open) for one business (Requirement 8.4).
    open_max: int = 50
    # Longest review the owner may paste. The base's privacy clean cuts at 2000 characters, so this stays below it.
    review_max_chars: int = 1500
    # Longest reply: a draft, an owner's own text or an approved text.
    reply_max_chars: int = 900
    # How long an item is kept (Requirement 8.5).
    demo_retention_hours: int = 24
    real_retention_days: int = 30

    @classmethod
    def from_settings(cls, settings: Settings) -> ReviewBuLimits:
        return cls(**cls._base_fields(settings))


__all__ = ["ReviewBuLimits"]
