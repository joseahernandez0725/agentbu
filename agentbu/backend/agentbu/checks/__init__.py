"""Deterministic rule checks (LengthLimitCheck, NumberCoverageCheck)."""

from agentbu.checks.registry import get_check, register_check
from agentbu.checks.length_limit import LengthLimitCheck  # registers "length_limit" on import
from agentbu.checks.number_coverage import NumberCoverageCheck  # registers "number_coverage" on import
from agentbu.checks.never_a_price import NeverAPriceCheck  # registers "never_a_price" on import
from agentbu.checks.no_private_facts import NoPrivateFactsCheck  # registers "no_private_facts" on import
from agentbu.checks.no_offer import NoOfferCheck  # registers "no_offer" on import
from agentbu.checks.non_empty_text import NonEmptyTextCheck  # public: an app's post checks run it first
from agentbu.checks.own_voice import OwnVoiceCheck  # registers "own_voice" on import
from agentbu.checks.required_lines import RequiredLinesCheck  # registers "required_lines" on import
from agentbu.checks.rule_checker import (
    DeterministicReport,
    RuleChecker,
    failed_checks_payload,
    non_compliance_reason,
)

__all__ = [
    "DeterministicReport",
    "LengthLimitCheck",
    "NeverAPriceCheck",
    "NoOfferCheck",
    "NoPrivateFactsCheck",
    "NonEmptyTextCheck",
    "NumberCoverageCheck",
    "OwnVoiceCheck",
    "RequiredLinesCheck",
    "RuleChecker",
    "failed_checks_payload",
    "get_check",
    "non_compliance_reason",
    "register_check",
]
