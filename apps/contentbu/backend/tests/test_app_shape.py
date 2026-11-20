"""contentbu has the shape the new-app hook builds, and its plugin works on the base.

ContentBu was built before the hook existed: the skeleton was extracted from it, and this file brings it into the same shape as
every app the hook builds. The checker is the base's one function (``agentbu.testing.app_shape.check_app``).
"""
from __future__ import annotations

import importlib
import sys
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from agentbu import PUBLIC_MODULES
from agentbu.api.app import create_app
from agentbu.plugin import AgentApp
from agentbu.testing.app_shape import check_app, import_problems

BACKEND = Path(__file__).resolve().parents[1]
APP_DIR = BACKEND.parent
NAME = "contentbu"


def _plugin():
    """The plugin named by the entry point in pyproject.toml."""
    if str(BACKEND) not in sys.path:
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


def test_the_package_imports_only_modules_from_the_public_list():
    assert import_problems(BACKEND / NAME, PUBLIC_MODULES) == []


def test_the_app_has_its_own_migration_branch_folder():
    """ContentBu's tables were created by revisions 0001 to 0008 of the base's chain, before the app had a branch of its own.
    Those revisions stay where they are (rewriting history would break every database). The folder starts empty: a new
    ContentBu table goes in a revision here, on this branch."""
    assert (BACKEND / NAME / "migrations" / "versions").is_dir()
