"""The one checker of an app's shape (the App_Shape that the new-app hook builds).

``check_app(app_dir)`` returns the problems of an app folder (``apps/<name>/``) as plain sentences: an empty list means the
app has the shape. The new-app hook's script and the all-apps test use this one function, so the hook and the test cannot
disagree about what an app is.

What it checks:

* the files of the shape exist (README, the app's pyproject, the package with ``plugin.py`` and ``api/health.py``, the
  ``migrations/versions`` folder, ``tests/test_app_shape.py``, the steering note);
* ``pyproject.toml`` names the app after its folder, depends on ``agentbu`` and declares exactly one entry point in the group
  ``agentbu.apps``, ``<name> = "<package>.plugin:plugin"``;
* the package imports from the base **only the modules listed in** ``agentbu.PUBLIC_MODULES`` and no name that starts with
  an underscore (the syntax tree is read, so a comment does not count);
* nothing in the app's backend names another app (the other folders of ``apps/``).

It reads files only: no app needs to be installed. Generic: it names no app.
"""
from __future__ import annotations

import ast
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

import agentbu

ENTRY_POINT_GROUP = "agentbu.apps"
SKIP_DIRS = {"__pycache__", ".venv", ".local", "node_modules", ".pytest_cache", ".hypothesis", ".mypy_cache"}
TEXT_SUFFIXES = {".py", ".toml", ".md", ".json", ".ini", ".txt"}


def package_name(name: str) -> str:
    return name.replace("-", "_")


def _files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or SKIP_DIRS & set(relative.parts) or any(p.endswith(".egg-info") for p in relative.parts):
            continue
        yield path


def required_files(name: str) -> list[str]:
    """Paths (relative to the repository root) the shape requires."""
    pkg = package_name(name)
    base = f"apps/{name}"
    return [
        f"{base}/README.md",
        f"{base}/backend/pyproject.toml",
        f"{base}/backend/{pkg}/__init__.py",
        f"{base}/backend/{pkg}/plugin.py",
        f"{base}/backend/{pkg}/api/health.py",
        f"{base}/backend/{pkg}/migrations/versions",
        f"{base}/backend/tests/test_app_shape.py",
        f".kiro/steering/{name}.md",
    ]


def other_app_names(app_dir: Path) -> list[str]:
    return sorted(p.name for p in app_dir.parent.iterdir() if p.is_dir() and p.name != app_dir.name and not p.name.startswith("."))


def import_problems(package_dir: Path, public: Iterable[str]) -> list[str]:
    """Imports from the base that are not public: a module outside ``public`` or a name that starts with an underscore."""
    allowed = set(public)
    problems: list[str] = []
    for path in sorted(package_dir.rglob("*.py")):
        if SKIP_DIRS & set(path.relative_to(package_dir).parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        where = path.relative_to(package_dir.parent).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module == "agentbu" or node.module.startswith("agentbu."):
                    if node.module not in allowed:
                        problems.append(f"{where}:{node.lineno}: imports {node.module}, which is not in agentbu.PUBLIC_MODULES")
                    for alias in node.names:
                        if alias.name.startswith("_"):
                            problems.append(f"{where}:{node.lineno}: imports the private name {node.module}.{alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if (alias.name == "agentbu" or alias.name.startswith("agentbu.")) and alias.name not in allowed:
                        problems.append(f"{where}:{node.lineno}: imports {alias.name}, which is not in agentbu.PUBLIC_MODULES")
    return problems


def naming_problems(backend_dir: Path, others: Iterable[str]) -> list[str]:
    """Files of the app's backend that name another app."""
    patterns = {other: re.compile(r"(?<![a-z0-9-])" + re.escape(other) + r"(?![a-z0-9-])", re.IGNORECASE) for other in others}
    problems: list[str] = []
    for path in _files(backend_dir):
        if path.suffix not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for other, pattern in patterns.items():
            if pattern.search(text):
                problems.append(f"{path.relative_to(backend_dir).as_posix()}: names another app ({other})")
    return problems


def check_app(app_dir: Path, *, other_apps: Iterable[str] | None = None) -> list[str]:
    """The problems of ``app_dir`` (``<repository>/apps/<name>``). Empty: the app has the shape."""
    app_dir = Path(app_dir).resolve()
    name = app_dir.name
    root = app_dir.parents[1]
    pkg = package_name(name)
    problems: list[str] = []

    for relative in required_files(name):
        if not (root / relative).exists():
            problems.append(f"missing {relative}")

    pyproject = app_dir / "backend" / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        project = data.get("project", {})
        if project.get("name") != name:
            problems.append(f"pyproject.toml: project name is {project.get('name')!r}, expected {name!r}")
        if not any(str(dep).replace(" ", "").lower().startswith("agentbu") for dep in project.get("dependencies", [])):
            problems.append("pyproject.toml: does not depend on agentbu")
        entries = project.get("entry-points", {}).get(ENTRY_POINT_GROUP, {})
        if entries != {name: f"{pkg}.plugin:plugin"}:
            problems.append(f"pyproject.toml: entry points of {ENTRY_POINT_GROUP} are {entries!r}, expected {{{name!r}: '{pkg}.plugin:plugin'}}")

    package_dir = app_dir / "backend" / pkg
    if package_dir.is_dir():
        problems += import_problems(package_dir, agentbu.PUBLIC_MODULES)
    others = list(other_apps) if other_apps is not None else other_app_names(app_dir)
    if (app_dir / "backend").is_dir():
        problems += naming_problems(app_dir / "backend", others)
    return problems


__all__ = ["check_app", "import_problems", "naming_problems", "other_app_names", "package_name", "required_files"]
