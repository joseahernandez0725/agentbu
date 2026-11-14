"""Pure checks on a profile before it is stored: TODO markers and rule data.

* A TODO marker (``TODO(owner)``) is a placeholder the owner must replace. A profile that still holds one
  must not be seeded or saved, or a made-up value could end up on a post.
* Rule data is the business data an industry's rules need (a license number). The style pack declares the
  fields; this module checks that each declared field is present and valid and that no undeclared key is
  present (a typo must not pass silently).

Nothing here returns or logs a value: messages carry paths and field names only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


TODO_RE = re.compile(r"TODO\(owner\)")


@dataclass(frozen=True)
class RuleDataIssue:
    """One problem with the rule data. ``field`` is a declared (or unknown) field name; no values."""

    field: str
    message: str


def find_todo_markers(value: Any, path: str = "") -> list[str]:
    """JSON paths of every string (at any depth) holding a TODO marker, in document order. Never values."""
    found: list[str] = []
    if isinstance(value, str):
        if TODO_RE.search(value):
            found.append(path or "$")
    elif isinstance(value, Mapping):
        for key, item in value.items():
            found.extend(find_todo_markers(item, f"{path}.{key}" if path else str(key)))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found.extend(find_todo_markers(item, f"{path}[{index}]"))
    return found


def validate_rule_data(pack: Any, rule_data: Mapping[str, str]) -> list[RuleDataIssue]:
    """Problems of ``rule_data`` against the fields the pack declares."""
    # Lazy: ``contentbu.style`` imports the loader, which imports the seed module, which imports this one.
    from contentbu.style.capabilities import pack_rule_data_fields

    fields = pack_rule_data_fields(pack)
    declared = {f.name for f in fields}
    issues: list[RuleDataIssue] = []
    for f in fields:
        if f.name not in rule_data or not str(rule_data[f.name]).strip():
            issues.append(RuleDataIssue(f.name, f"missing ({f.description})"))
            continue
        message = f.validate(rule_data[f.name])
        if message:
            issues.append(RuleDataIssue(f.name, message))
    for key in rule_data:
        if key not in declared:
            issues.append(RuleDataIssue(key, "unknown rule data field for this industry"))
    return issues
