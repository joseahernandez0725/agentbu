"""Hybrid-capture task 1.3: which route takes a capture made with an ``extension`` token?

A developer tool, not part of the test suite and not imported by the app. Run it explicitly, from
``apps/contentbu/backend`` with the virtual environment active::

    pytest scripts/extension_route_check.py -s -p no:cacheprovider

It reuses the test fixtures (a disposable ``*_test`` database, fake Nebius), issues tokens at run time,
and prints the status codes. It stores no value outside the test database and calls no live service.
"""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from capture_support import FakeComponents, bearer, issue_token, temp_business  # noqa: E402

from contentbu.api.app import create_app
from contentbu.limits import ContentBuLimits

TEXT = "A quote for a 3-room repaint on 12 Mar covers prep and two coats."
LINK = "https://example.com/quote-guide"
HOSTED_ORIGIN = "https://contentbu-73210.web.app"

pytestmark = pytest.mark.integration


def _client(app: object) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def test_extension_token_routes(session_factory) -> None:
    fakes = FakeComponents()
    app = create_app(session_factory, component_factory=fakes.factory, limits=ContentBuLimits())
    async with temp_business(session_factory, "Route Check Co") as (_repo, _session, bid):
        token = await issue_token(session_factory, bid, "extension")
        body = {"content": TEXT, "source_url": LINK, "source_title": "Guide"}
        async with _client(app) as c:
            pwa_route = await c.post(f"/api/businesses/{bid}/captures", json=body, headers=bearer(token))
            ext_route = await c.post("/api/extension/captures", json=body, headers=bearer(token))
        print(f"\nRESULT POST /api/businesses/<id>/captures with an extension token: {pwa_route.status_code}")
        print(f"RESULT POST /api/extension/captures with an extension token: {ext_route.status_code}")
        print(f"RESULT nebius calls: {fakes.nebius_calls}")


async def test_cors_preflight(session_factory) -> None:
    fakes = FakeComponents()
    refused = create_app(session_factory, component_factory=fakes.factory, limits=ContentBuLimits())
    allowed = create_app(
        session_factory,
        component_factory=fakes.factory,
        limits=ContentBuLimits(cors_allowed_origins=(HOSTED_ORIGIN,)),
    )
    headers = {
        "Origin": HOSTED_ORIGIN,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    for label, app in (("no setting", refused), ("origin listed", allowed)):
        async with _client(app) as c:
            r = await c.options("/api/businesses/00000000-0000-0000-0000-000000000000/captures", headers=headers)
        print(
            f"RESULT preflight ({label}): {r.status_code}, "
            f"allow-origin={r.headers.get('access-control-allow-origin')!r}, "
            f"allow-headers={r.headers.get('access-control-allow-headers')!r}"
        )
