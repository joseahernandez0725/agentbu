"""One migration command for the base and every installed app (lean-base spec, Question 1).

The base's chain (``0001`` ...) lives in ``agentbu/backend/alembic/versions``. An app that needs its own tables keeps them in its
own Alembic **branch**: a folder its plugin names as ``migrations_dir``, whose first revision has ``branch_labels = ("<app>",)``,
``down_revision = None`` and, when it refers to a base table, ``depends_on`` a base revision. Alembic reads the list of version
folders before ``env.py`` runs, so the list cannot be extended there; this wrapper builds the configuration with the base's folder
plus every installed app's folder, then runs an ordinary Alembic command::

    python -m agentbu.migrate -x db=test upgrade heads
    python -m agentbu.migrate heads

Plain ``alembic`` (``alembic.ini``) keeps working on the base's chain alone, and while no app has a revision both give the same
result. Once an app has one, use ``upgrade heads`` (every branch), not ``upgrade head``.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from alembic.config import CommandLine, Config

BACKEND_DIR = Path(__file__).resolve().parents[1]  # agentbu/backend
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
BASE_VERSIONS = BACKEND_DIR / "alembic" / "versions"


def version_locations(plugins: Sequence[object]) -> list[Path]:
    """The base's version folder, then each plugin's ``migrations_dir`` that exists, in plugin order."""
    found = [BASE_VERSIONS]
    for plugin in plugins:
        folder = getattr(plugin, "migrations_dir", None)
        if folder is not None and Path(folder).is_dir() and Path(folder).resolve() not in {p.resolve() for p in found}:
            found.append(Path(folder))
    return found


def build_config(plugins: Sequence[object] | None = None, cmd_opts: object | None = None) -> Config:
    """An Alembic ``Config`` for ``alembic.ini`` with the version folders of the base and of ``plugins``.

    ``plugins`` defaults to the installed apps (``agentbu.apps`` entry points). Paths are separated with the operating system's
    separator, so a Windows path (``D:\\...``) or a folder name with a space is read whole.
    """
    if plugins is None:
        from agentbu.plugin import discover_plugins

        plugins = discover_plugins()
    config = Config(str(ALEMBIC_INI), cmd_opts=cmd_opts)
    config.set_main_option("path_separator", "os")
    import os

    config.set_main_option(
        "version_locations", os.pathsep.join(str(p).replace("%", "%%") for p in version_locations(plugins))
    )
    return config


def main(argv: Sequence[str] | None = None, plugins: Sequence[object] | None = None) -> None:
    """Run an Alembic command (the same arguments as ``alembic``, without ``-c``) over the base and every installed app."""
    cli = CommandLine(prog="python -m agentbu.migrate")
    options = cli.parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if not hasattr(options, "cmd"):
        cli.parser.error("too few arguments")
    cli.run_cmd(build_config(plugins, cmd_opts=options), options)


if __name__ == "__main__":
    main()
