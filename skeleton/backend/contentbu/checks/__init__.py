"""Deterministic rule checks (LengthLimitCheck, NumberCoverageCheck)."""

from contentbu.checks.registry import get_check, register_check
from contentbu.checks.length_limit import LengthLimitCheck  # registers "length_limit" on import
from contentbu.checks.number_coverage import NumberCoverageCheck  # registers "number_coverage" on import
from contentbu.checks.own_voice import OwnVoiceCheck  # registers "own_voice" on import
from contentbu.checks.required_lines import RequiredLinesCheck  # registers "required_lines" on import
from contentbu.checks.rule_checker import (
    DeterministicReport,
    RuleChecker,
    failed_checks_payload,
    non_compliance_reason,
)

__all__ = [
    "DeterministicReport",
    "LengthLimitCheck",
    "NumberCoverageCheck",
    "OwnVoiceCheck",
    "RequiredLinesCheck",
    "RuleChecker",
    "failed_checks_payload",
    "get_check",
    "non_compliance_reason",
    "register_check",
]
