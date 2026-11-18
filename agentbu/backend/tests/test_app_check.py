"""The real App Check verifier, with keys made for the test: nothing here calls the network.

A key pair is generated per run; the "Firebase" key set is served by a fake fetch that counts its calls. Any attempt to open a URL
fails the test, so the default fetch is never used by accident.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from agentbu.auth.errors import AuthenticationError, PublicClosedError
from agentbu.tools.app_check import (
    ISSUER_PREFIX,
    KEYS_MAX_AGE_S,
    FirebaseAppCheckGate,
    JwksCache,
    build_app_check_gate,
    fetch_jwks,
)
from agentbu.tools.public import AppCheckGate

NUMBER = "123456789012"
OTHER_NUMBER = "999999999999"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to open a URL")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


def _key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


KEY, OTHER_KEY = _key(), _key()


def _jwk(private_key, kid: str) -> dict:
    data = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    return {**data, "kid": kid, "alg": "RS256", "use": "sig"}


class FakeFirebase:
    """Serves a key set and counts the fetches. ``fail`` makes the next fetches raise."""

    def __init__(self, *keys: dict) -> None:
        self.keys = list(keys)
        self.calls = 0
        self.fail = False

    async def __call__(self):
        self.calls += 1
        if self.fail:
            raise OSError("network down")
        return {"keys": self.keys}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def token(
    *,
    key=KEY,
    kid="k1",
    number=NUMBER,
    alg="RS256",
    typ="JWT",
    exp_in=3600,
    claims: dict | None = None,
    drop: tuple[str, ...] = (),
) -> str:
    now = int(time.time())
    payload = {
        "iss": f"{ISSUER_PREFIX}{number}",
        "aud": [f"projects/{number}", "projects/my-project-id"],
        "sub": "1:123456789012:web:abcdef",
        "iat": now,
        "exp": now + exp_in,
        **(claims or {}),
    }
    for name in drop:
        payload.pop(name, None)
    headers = {"kid": kid, "typ": typ} if kid is not None else {"typ": typ}
    if typ is None:
        headers.pop("typ")
    return jwt.encode(payload, key, algorithm=alg, headers=headers)


def gate(firebase: FakeFirebase, clock: Clock | None = None) -> FirebaseAppCheckGate:
    return FirebaseAppCheckGate(NUMBER, keys=JwksCache(firebase, clock=clock or Clock()))


def verify(g: FirebaseAppCheckGate, value: str | None) -> None:
    asyncio.run(g.verify(value))


def test_a_valid_token_passes_and_the_gate_has_the_protocol_shape():
    g = gate(FakeFirebase(_jwk(KEY, "k1")))
    assert isinstance(g, AppCheckGate)
    verify(g, token())


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(lambda: None, id="no token"),
        pytest.param(lambda: "", id="empty"),
        pytest.param(lambda: "not.a.jwt", id="malformed"),
        pytest.param(lambda: token(number=OTHER_NUMBER), id="another project (iss and aud)"),
        pytest.param(lambda: token(claims={"iss": f"{ISSUER_PREFIX}{OTHER_NUMBER}"}), id="wrong issuer"),
        pytest.param(lambda: token(claims={"iss": f"https://evil.example/{NUMBER}"}), id="issuer from another host"),
        pytest.param(lambda: token(claims={"aud": [f"projects/{OTHER_NUMBER}"]}), id="wrong audience"),
        pytest.param(lambda: token(exp_in=-3600), id="expired"),
        pytest.param(lambda: token(drop=("exp",)), id="no exp"),
        pytest.param(lambda: token(drop=("aud",)), id="no aud"),
        pytest.param(lambda: token(drop=("sub",)), id="no sub"),
        pytest.param(lambda: token(key=OTHER_KEY), id="signed by another key"),
        pytest.param(lambda: token(kid=None), id="no kid"),
        pytest.param(lambda: token(typ="at+jwt"), id="wrong type"),
        pytest.param(lambda: token(key=KEY, alg="RS512"), id="another RSA algorithm"),
        pytest.param(lambda: token(key="a-shared-secret-of-enough-length-1234", alg="HS256"), id="HMAC"),
        pytest.param(lambda: jwt.encode({"iss": f"{ISSUER_PREFIX}{NUMBER}"}, None, algorithm="none", headers={"kid": "k1"}), id="alg none"),
    ],
)
def test_a_bad_token_is_refused_with_401(bad):
    with pytest.raises(AuthenticationError):
        verify(gate(FakeFirebase(_jwk(KEY, "k1"))), bad())


def test_the_keys_are_cached_and_fetched_again_after_six_hours():
    firebase, clock = FakeFirebase(_jwk(KEY, "k1")), Clock()
    g = gate(firebase, clock)
    for _ in range(5):
        verify(g, token())
    assert firebase.calls == 1
    clock.now += KEYS_MAX_AGE_S - 1
    verify(g, token())
    assert firebase.calls == 1
    clock.now += 2
    verify(g, token())
    assert firebase.calls == 2


def test_a_rotated_key_is_fetched_once_and_junk_kids_cannot_hammer_the_endpoint():
    firebase, clock = FakeFirebase(_jwk(KEY, "k1")), Clock()
    g = gate(firebase, clock)
    verify(g, token())
    firebase.keys.append(_jwk(OTHER_KEY, "k2"))  # Firebase rotates in a new key
    clock.now += 61
    verify(g, token(key=OTHER_KEY, kid="k2"))
    assert firebase.calls == 2
    for n in range(20):  # unknown kids within a minute: no new fetch
        with pytest.raises(AuthenticationError):
            verify(g, token(kid=f"junk-{n}"))
    assert firebase.calls == 2


def test_keys_that_cannot_be_fetched_close_the_route_and_never_open_it():
    firebase = FakeFirebase(_jwk(KEY, "k1"))
    firebase.fail = True
    with pytest.raises(PublicClosedError):
        verify(gate(firebase), token())


def test_a_failed_refetch_keeps_fresh_keys_but_expired_keys_close_the_route():
    firebase, clock = FakeFirebase(_jwk(KEY, "k1")), Clock()
    g = gate(firebase, clock)
    verify(g, token())
    firebase.fail = True
    clock.now += 120
    with pytest.raises(AuthenticationError):  # unknown kid, refetch failed, the fresh keys still answer
        verify(g, token(kid="k9"))
    verify(g, token())  # the known key still works
    clock.now += KEYS_MAX_AGE_S
    with pytest.raises(PublicClosedError):
        verify(g, token())


def test_an_empty_or_broken_key_set_closes_the_route():
    with pytest.raises(PublicClosedError):
        verify(gate(FakeFirebase()), token())


def test_the_project_number_must_be_digits_and_the_gate_exists_only_when_it_is_set():
    with pytest.raises(ValueError):
        FirebaseAppCheckGate("my-project-id")
    assert build_app_check_gate(SimpleNamespace(FIREBASE_PROJECT_NUMBER="")) is None
    assert build_app_check_gate(SimpleNamespace()) is None
    assert isinstance(build_app_check_gate(SimpleNamespace(FIREBASE_PROJECT_NUMBER=NUMBER)), FirebaseAppCheckGate)


def test_the_setting_accepts_digits_only():
    from pydantic import ValidationError

    from agentbu.testing.nebius_support import make_settings

    assert make_settings(FIREBASE_PROJECT_NUMBER=NUMBER).FIREBASE_PROJECT_NUMBER == NUMBER
    assert make_settings().FIREBASE_PROJECT_NUMBER == ""
    with pytest.raises(ValidationError):
        make_settings(FIREBASE_PROJECT_NUMBER="my-project")


def test_the_default_fetch_refuses_a_url_that_is_not_https_and_the_test_network_guard_holds():
    with pytest.raises(ValueError):
        asyncio.run(fetch_jwks("http://firebaseappcheck.googleapis.com/v1/jwks"))
    with pytest.raises(AssertionError, match="tried to open a URL"):
        asyncio.run(fetch_jwks())
