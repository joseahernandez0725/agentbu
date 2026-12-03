"""The shape of the backend with every app installed in one environment, the way the production image installs them.

Not part of any app's suite (each suite runs with only its own app, which is what proves the base needs no app). CI runs it in a venv
that holds the base and every app together (`.github/workflows/ci.yml`, step "Every app in one venv"):

    pytest deploy/test_all_apps_shape.py

It needs DATABASE_URL and NEBIUS_API_KEY in the environment (any values: nothing connects), like the production entry point.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from agentbu.api.app import create_default_app
from agentbu.plugin import discover_plugins

APPS = {"contentbu", "supportbu", "reviewbu"}


def test_every_app_is_found_through_the_entry_point_group():
    assert APPS <= {plugin.name for plugin in discover_plugins()}


def test_the_production_entry_point_serves_every_app_in_one_process():
    app = create_default_app()
    paths = set(app.openapi()["paths"])
    assert "/api/supportbu/health" in paths and "/api/demo-businesses" in paths
    # SupportBu's public and owner routes are there, beside ContentBu's.
    assert any(p.startswith("/api/public/businesses/{business_id}/") for p in paths)
    health = TestClient(app).get("/api/supportbu/health")  # no lifespan, no database
    assert "/api/reviewbu/health" in paths and TestClient(app).get("/api/reviewbu/health").json() == {"app": "reviewbu", "ok": True}
    assert "/api/reviewbu/businesses/{business_id}/replies" in paths
    assert health.status_code == 200 and health.json() == {"app": "supportbu", "ok": True}


def test_the_limits_are_one_object_that_both_apps_read():
    from contentbu.limits import ContentBuLimits
    from reviewbu.limits import ReviewBuLimits
    from supportbu.limits import SupportBuLimits

    limits = create_default_app().state.limits
    assert isinstance(limits, (ContentBuLimits, SupportBuLimits, ReviewBuLimits))
    assert all(isinstance(limits, cls) for cls in (ContentBuLimits, SupportBuLimits, ReviewBuLimits))
