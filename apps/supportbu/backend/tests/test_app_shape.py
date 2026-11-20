"""supportbu has the shape the new-app hook builds, and its plugin works on the base."""
from __future__ import annotations

import importlib
import sys
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from agentbu.api.app import create_app
from agentbu.plugin import AgentApp
from agentbu.testing.app_shape import check_app

BACKEND = Path(__file__).resolve().parents[1]
APP_DIR = BACKEND.parent
NAME = "supportbu"


def _plugin():
    """The plugin named by the entry point in pyproject.toml, imported without installing the package."""
    sys.path.insert(0, str(BACKEND))
    pyproject = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    target = pyproject["project"]["entry-points"]["agentbu.apps"][NAME]
    module, _, attribute = target.partition(":")
    return getattr(importlib.import_module(module), attribute)


def test_the_plugin_loads_and_is_named_after_the_app():
    plugin = _plugin()
    assert isinstance(plugin, AgentApp)
    assert plugin.name == NAME


def test_the_health_route_answers_without_a_database():
    app = create_app(None, plugins=[_plugin()])  # type: ignore[arg-type]
    response = TestClient(app).get(f"/api/{NAME}/health")
    assert response.status_code == 200
    assert response.json() == {"app": NAME, "ok": True}


def test_the_app_has_the_shape_and_uses_only_public_tools():
    assert check_app(APP_DIR) == []
