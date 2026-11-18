"""The real App Check gate of public routes: a Firebase App Check token, verified on the server.

Steps, from Firebase's guide for a custom backend (https://firebase.google.com/docs/app-check/custom-resource-backend, read on
19 Nov 2026):

1. The public keys come from ``https://firebaseappcheck.googleapis.com/v1/jwks``. They rotate, so they are fetched, not written
   down, and cached for at most 6 hours (Firebase's limit).
2. The signature is checked with the key named by the token's ``kid``.
3. The header's algorithm is ``RS256`` (nothing else is accepted, so ``none`` and HMAC tricks fail).
4. The header's type is ``JWT``.
5. ``iss`` is ``https://firebaseappcheck.googleapis.com/<project number>``.
6. ``exp`` is in the future.
7. ``aud`` contains ``projects/<project number>``.

The project number comes from the ``FIREBASE_PROJECT_NUMBER`` setting. A bad token answers 401 (``AuthenticationError``); keys that
cannot be fetched close the routes for that request (503 ``PublicClosedError``), never open them. The token is never logged.

The fetch is injectable (``fetch``), so tests sign tokens with a key of their own and nothing calls the network.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import jwt
from jwt import PyJWK, PyJWKSet

from agentbu.auth.errors import AuthenticationError, PublicClosedError

JWKS_URL = "https://firebaseappcheck.googleapis.com/v1/jwks"
ISSUER_PREFIX = "https://firebaseappcheck.googleapis.com/"
KEYS_MAX_AGE_S = 6 * 3600  # Firebase: cache the keys for up to 6 hours
REFETCH_MIN_INTERVAL_S = 60  # an unknown kid refetches at most once a minute, so junk tokens cannot hammer the endpoint
FETCH_TIMEOUT_S = 5
LEEWAY_S = 30  # clock difference tolerated on exp and iat

JwksFetch = Callable[[], Awaitable[Mapping[str, Any]]]


async def fetch_jwks(url: str = JWKS_URL, timeout: float = FETCH_TIMEOUT_S) -> Mapping[str, Any]:
    """The key set from Firebase (a blocking HTTPS call run in a thread). Only ``https`` is allowed."""
    if not url.startswith("https://"):
        raise ValueError("the key set must come from an https URL")

    def get() -> Mapping[str, Any]:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (https checked above)
            return json.loads(response.read().decode("utf-8"))

    return await asyncio.to_thread(get)


class JwksCache:
    """Firebase's public keys by ``kid``, fetched on first use and again when older than ``max_age_s`` or when a token names a key
    that is not in the set (key rotation), but not more than once per ``refetch_min_interval_s`` for an unknown key."""

    def __init__(
        self,
        fetch: JwksFetch,
        *,
        max_age_s: float = KEYS_MAX_AGE_S,
        refetch_min_interval_s: float = REFETCH_MIN_INTERVAL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._max_age_s = max_age_s
        self._refetch_min_interval_s = refetch_min_interval_s
        self._clock = clock
        self._keys: dict[str, PyJWK] = {}
        self._fetched_at: float | None = None
        self._lock = asyncio.Lock()

    async def key(self, kid: str) -> PyJWK | None:
        """The key named ``kid``, or ``None`` when Firebase has no such key. Raises ``PublicClosedError`` when the keys cannot be had."""
        now = self._clock()
        if self._fetched_at is None or now - self._fetched_at >= self._max_age_s:
            await self._refresh(force=True)
        elif kid not in self._keys and now - self._fetched_at >= self._refetch_min_interval_s:
            await self._refresh(force=False)
        return self._keys.get(kid)

    async def _refresh(self, *, force: bool) -> None:
        async with self._lock:
            now = self._clock()
            if self._fetched_at is not None:  # another request may have refreshed while this one waited
                age = now - self._fetched_at
                if (force and age < self._max_age_s and self._keys) or (not force and age < self._refetch_min_interval_s):
                    return
            try:
                data = await self._fetch()
                keys = {k.key_id: k for k in PyJWKSet.from_dict(dict(data)).keys if k.key_id}
            except Exception:
                if self._keys and self._fetched_at is not None and now - self._fetched_at < self._max_age_s:
                    return  # an unknown-kid refetch failed: the keys in hand are still fresh
                raise PublicClosedError() from None
            self._keys = keys
            self._fetched_at = now


class FirebaseAppCheckGate:
    """``AppCheckGate`` for Firebase App Check tokens of one Firebase project (``project_number``)."""

    def __init__(self, project_number: str, *, keys: JwksCache | None = None) -> None:
        number = project_number.strip()
        if not number.isdigit():
            raise ValueError("FIREBASE_PROJECT_NUMBER must be the project's number (digits only)")
        self._issuer = f"{ISSUER_PREFIX}{number}"
        self._audience = f"projects/{number}"
        self._keys = keys or JwksCache(fetch_jwks)

    async def verify(self, token: str | None) -> None:
        if not token:
            raise AuthenticationError()
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise AuthenticationError() from None
        kid = header.get("kid")
        if header.get("alg") != "RS256" or header.get("typ") != "JWT" or not isinstance(kid, str) or not kid:
            raise AuthenticationError()
        key = await self._keys.key(kid)  # PublicClosedError when the keys cannot be fetched
        if key is None:
            raise AuthenticationError()
        try:
            jwt.decode(
                token,
                key=key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=LEEWAY_S,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError:
            raise AuthenticationError() from None


def build_app_check_gate(settings: object) -> FirebaseAppCheckGate | None:
    """The gate a deployment uses: one when ``FIREBASE_PROJECT_NUMBER`` is set, else ``None`` (public routes stay closed)."""
    number = str(getattr(settings, "FIREBASE_PROJECT_NUMBER", "") or "").strip()
    return FirebaseAppCheckGate(number) if number else None


__all__ = [
    "FirebaseAppCheckGate",
    "JWKS_URL",
    "JwksCache",
    "KEYS_MAX_AGE_S",
    "build_app_check_gate",
    "fetch_jwks",
]
