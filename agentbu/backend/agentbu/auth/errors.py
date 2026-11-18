"""Errors of the authentication and rate-limit layer (mapped to HTTP in ``api/app.py``)."""

from __future__ import annotations

import math

UNAUTHORIZED_MESSAGE = "Missing or invalid access token."
FORBIDDEN_MESSAGE = "This access token cannot be used here."

_PLURAL = {"capture": "captures", "generation": "generations", "public": "requests"}
CLOSED_MESSAGE = "This service is not available."


class AuthenticationError(Exception):
    """Missing, malformed, unknown, wrong or revoked token (401). Says nothing more."""

    def __init__(self) -> None:
        super().__init__(UNAUTHORIZED_MESSAGE)


class ForbiddenError(Exception):
    """A valid token used outside the scope of its label (403)."""

    def __init__(self) -> None:
        super().__init__(FORBIDDEN_MESSAGE)


class PublicClosedError(Exception):
    """A public route is closed on purpose (no App Check gate configured in production, or no key for the limits) (503).

    Fail closed: a deployment that forgot a setting answers nothing to strangers instead of answering without the gate.
    """

    def __init__(self) -> None:
        super().__init__(CLOSED_MESSAGE)


class RateLimitExceeded(Exception):
    """A token used up its hourly budget for ``kind`` (429)."""

    def __init__(self, kind: str, limit: int, retry_after_s: int) -> None:
        self.kind = kind
        self.limit = limit
        self.retry_after_s = max(1, min(3600, retry_after_s))
        super().__init__(self.message)

    @property
    def plural(self) -> str:
        return _PLURAL.get(self.kind, self.kind)

    @property
    def message(self) -> str:
        minutes = max(1, math.ceil(self.retry_after_s / 60))
        unit = "minute" if minutes == 1 else "minutes"
        return (
            f"You reached the hourly limit for {self.plural} ({self.limit} per hour). "
            f"Try again in {minutes} {unit}."
        )


__all__ = [
    "AuthenticationError",
    "CLOSED_MESSAGE",
    "PublicClosedError",
    "FORBIDDEN_MESSAGE",
    "ForbiddenError",
    "RateLimitExceeded",
    "UNAUTHORIZED_MESSAGE",
]
