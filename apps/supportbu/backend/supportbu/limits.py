"""SupportBu's limits: the base ``AppLimits`` plus how many quote requests one address and one business may leave per hour, and how
long one conversation may be.

Every field has a default and no setting of its own: the values are the spec's (Requirement 11), and a test passes others. The
call limits per address and per business are the base's (``public_per_ip_per_hour``, ``public_per_business_per_hour``), shared with
every app.
"""
from __future__ import annotations

from dataclasses import dataclass

from agentbu.config import Settings
from agentbu.limits import AppLimits


@dataclass(frozen=True)
class SupportBuLimits(AppLimits):
    # Quote requests created per sliding hour, counted apart from the call limits (Requirement 11.5).
    handoffs_per_ip_per_hour: int = 3
    handoffs_per_business_per_hour: int = 20
    # Customer turns in one conversation; at the limit the conversation ends (Requirement 11.4).
    max_customer_turns: int = 8

    @classmethod
    def from_settings(cls, settings: Settings) -> SupportBuLimits:
        return cls(**cls._base_fields(settings))


__all__ = ["SupportBuLimits"]
