"""Build a new app's skeleton from ``.kiro/templates/new-app/`` (the work of the new-app hook, made deterministic).

    python .kiro/scripts/new_app.py <name> [--root <repository root>]

Reads ``apps/<name>/APP.md`` (the only source of the app's facts), renders every template with the name, the Python package
name and the plugin class name, and writes the App_Shape under ``apps/<name>/``. It never overwrites a file, never touches
``agentbu/``, another app or ``deploy/``, and stops (exit code 1) with a message when a stop condition holds:

* the name is not lower-case letters, digits and hyphens (and does not start or end with a hyphen);
* ``apps/<name>/backend/`` already exists;
* the name is used by an installed plugin (entry-point group ``agentbu.apps``);
* ``APP.md`` is missing or empty.

Standard library only. ``build_app`` is what the tests call.
"""
from __future__ import annotations

import argparse
import re
import sys
from importlib.metadata import entry_points
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "new-app"
TODO_TOOLS = "- TODO(owner): list the AgentBu tools this app uses (see `.kiro/steering/new-app.md`)."


class NewAppError(Exception):
    """A stop condition of the recipe: nothing was written."""


def package_name(name: str) -> str:
    return name.replace("-", "_")


def class_name(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("-"))


def installed_plugin_names() -> set[str]:
    return {entry.name for entry in entry_points(group="agentbu.apps")}


def read_app_md(app_dir: Path) -> tuple[str, str]:
    """(description, tools): the first paragraph that is not a heading, and the bullet lines under a heading about tools."""
    path = app_dir / "APP.md"
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        raise NewAppError(f"{path} is missing or empty: describe what the app does, who talks to it and which tools it uses")
    text = path.read_text(encoding="utf-8")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip() and not p.strip().startswith("#")]
    description = paragraphs[0] if paragraphs else "TODO(owner): describe the app."
    tools: list[str] = []
    in_tools = False
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            in_tools = "tool" in line.lower()
        elif in_tools and line.strip().startswith(("-", "*")):
            tools.append(line.strip())
    return description, "\n".join(tools) if tools else TODO_TOOLS


def check_stop_conditions(root: Path, name: str, taken: set[str] | None = None) -> None:
    if not NAME_RE.fullmatch(name):
        raise NewAppError(f"{name!r} is not lower-case letters, digits and hyphens")
    if (root / "apps" / name / "backend").exists():
        raise NewAppError(f"apps/{name}/backend already exists: never overwrite an app")
    if name in (installed_plugin_names() if taken is None else taken):
        raise NewAppError(f"{name!r} is already the name of an installed plugin")


def _render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def build_app(root: Path, name: str, *, taken: set[str] | None = None) -> list[Path]:
    """Write the App_Shape of ``name`` under ``root/apps/<name>``. Returns the files written, relative to ``root``."""
    check_stop_conditions(root, name, taken)
    app_dir = root / "apps" / name
    description, tools = read_app_md(app_dir)
    values = {
        "__NAME__": name,
        "__PKG__": package_name(name),
        "__CLASS__": class_name(name),
        "__DESCRIPTION__": description,
        "__TOOLS__": tools,
    }
    planned: list[tuple[Path, str]] = []
    for template in sorted(p for p in TEMPLATES.rglob("*.tmpl") if p.is_file()):
        relative = template.relative_to(TEMPLATES)
        if relative.parts[0] == "steering-note.md.tmpl":
            target = root / ".kiro" / "steering" / f"{name}.md"
        else:
            target = app_dir / Path(_render(relative.as_posix(), values)).with_suffix("")
        planned.append((target, _render(template.read_text(encoding="utf-8"), values)))
    # Decide everything before writing anything: a stop leaves nothing half built.
    for target, _ in planned:
        if target.exists():
            raise NewAppError(f"{target} already exists: never overwrite")
    written: list[Path] = []
    for target, content in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        written.append(target.relative_to(root))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    try:
        written = build_app(args.root, args.name)
    except NewAppError as exc:
        print(f"STOP: {exc}")
        return 1
    for path in written:
        print(f"wrote {path.as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
