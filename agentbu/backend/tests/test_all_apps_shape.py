"""Every app under ``apps/`` has the shape the new-app hook produces.

The test reads the real ``apps/`` folder and runs the one checker (``agentbu.testing.app_shape.check_app``, the same function the
hook's script uses) on each folder that has a ``backend/``. An app the hook built and an app that came before the hook are held to
the same list: the files of the shape, the entry point named after the folder, imports only from ``agentbu.PUBLIC_MODULES``, and no
other app named in its backend. A folder with no ``backend/`` is a placeholder: it is reported as not built, not failed.

Generic: it names no app, so a new app is covered the moment its folder exists. It reads files only (no app has to be installed).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agentbu.testing.app_shape import check_app, required_files

ROOT = Path(__file__).resolve().parents[3]  # the repository
APPS = ROOT / "apps"


def app_folders(apps: Path = APPS) -> list[Path]:
    return sorted(p for p in apps.iterdir() if p.is_dir() and not p.name.startswith("."))


def is_built(app_dir: Path) -> bool:
    return (app_dir / "backend").is_dir()


def report(apps: Path = APPS) -> dict[str, str]:
    """``{app: 'built' | 'not built'}`` for every folder of ``apps``."""
    return {p.name: ("built" if is_built(p) else "not built") for p in app_folders(apps)}


BUILT = [p for p in app_folders() if is_built(p)]
NOT_BUILT = [p for p in app_folders() if not is_built(p)]


def test_there_is_at_least_one_built_app():
    assert BUILT, f"no folder under {APPS} has a backend/"


@pytest.mark.parametrize("app_dir", BUILT, ids=lambda p: p.name)
def test_every_built_app_has_the_shape_and_uses_only_public_tools(app_dir):
    assert check_app(app_dir) == []


@pytest.mark.parametrize("app_dir", BUILT, ids=lambda p: p.name)
def test_every_built_app_has_every_file_of_the_shape(app_dir):
    missing = [relative for relative in required_files(app_dir.name) if not (ROOT / relative).exists()]
    assert missing == []


def test_a_placeholder_in_the_real_apps_folder_is_reported_not_built_and_not_checked():
    """Placeholders (a folder with no backend/) are listed as not built and are never run through the checker."""
    for app_dir in NOT_BUILT:
        assert report()[app_dir.name] == "not built"
    assert set(report().values()) <= {"built", "not built"}
    assert not [p for p in BUILT if report()[p.name] != "built"]


def test_the_report_tells_built_from_not_built_in_a_temporary_apps_folder(tmp_path):
    (tmp_path / "built-app" / "backend").mkdir(parents=True)
    (tmp_path / "placeholder-app").mkdir()
    (tmp_path / "placeholder-app" / "README.md").write_text("later\n", encoding="utf-8")
    (tmp_path / ".hidden").mkdir()
    assert report(tmp_path) == {"built-app": "built", "placeholder-app": "not built"}


def test_a_built_app_missing_part_of_the_shape_is_not_accepted(tmp_path):
    """The checker the all-apps test runs does reject an app with a backend and nothing else."""
    (tmp_path / "apps" / "half-app" / "backend").mkdir(parents=True)
    problems = check_app(tmp_path / "apps" / "half-app")
    assert any("missing apps/half-app/backend/pyproject.toml" in p for p in problems)
    assert any("missing .kiro/steering/half-app.md" in p for p in problems)
