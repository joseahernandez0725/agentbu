"""Check the production settings file (``deploy/service.env.yaml``) before a release.

Applies requirements 6.2 to 6.4 of the deployment spec:

* ``MCP_ALLOWED_HOSTS`` is set and has no ``*``.
* ``CORS_ALLOWED_ORIGINS`` has no ``*`` and lists no origin of our own hosting (same origin needs no CORS).
* ``PUBLIC_DEMO_BUSINESS_IDS`` holds UUIDs only.
* No secret setting (``NEBIUS_API_KEY``, ``DATABASE_URL``) is in the file: those come from Secret Manager.

Messages name the setting and never print its value. ``--release`` is stricter: a ``<placeholder>`` left in the file, or
no demo business id, also fails (``--allow-no-demo`` waives the second one before seeding).

Usage: ``apps/contentbu/backend/.venv/bin/python deploy/check_config.py [--release] [path]`` (exit 0 when clean, 1 when a rule is broken, 2 on a bad file).
"""
from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

DEFAULT_PATH = Path(__file__).resolve().parent / "service.env.yaml"

# Hosting sites of the project answer on these suffixes. An origin on them is our own (same origin: no CORS needed).
HOSTING_SUFFIXES = (".web.app", ".firebaseapp.com")
SECRET_SETTINGS = ("NEBIUS_API_KEY", "DATABASE_URL", "TEST_DATABASE_URL", "PUBLIC_IP_HASH_KEY", "JUDGES_CODE_HASHES")
PLACEHOLDER = re.compile(r"<[^<>]*>")


class ConfigFileError(ValueError):
    """The settings file is not a flat ``KEY: "value"`` map."""


def _items(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _is_placeholder(item: str) -> bool:
    return bool(PLACEHOLDER.fullmatch(item))


def _origin_host(origin: str) -> str:
    return (urlsplit(origin).hostname or "").lower()


def check_settings(env: Mapping[str, str], *, release: bool = False, allow_no_demo: bool = False) -> list[str]:
    """Problems found, each naming a setting and never its value. Empty list: the settings pass."""
    problems: list[str] = []

    hosts = _items(env.get("MCP_ALLOWED_HOSTS", ""))
    if not hosts:
        problems.append("MCP_ALLOWED_HOSTS is empty: set the public host names of the MCP endpoint")
    elif any("*" in h for h in hosts):
        problems.append("MCP_ALLOWED_HOSTS contains '*': list the exact host names")
    elif release and any(_is_placeholder(h) for h in hosts):
        problems.append("MCP_ALLOWED_HOSTS still holds a <placeholder>")

    origins = _items(env.get("CORS_ALLOWED_ORIGINS", ""))
    if any("*" in o for o in origins):
        problems.append("CORS_ALLOWED_ORIGINS contains '*': list the exact origins")
    own = {h.lower() for h in hosts if not _is_placeholder(h) and "*" not in h}
    for origin in origins:
        host = _origin_host(origin)
        if host and (host in own or host.endswith(HOSTING_SUFFIXES)):
            problems.append("CORS_ALLOWED_ORIGINS lists an origin of our own hosting: same origin needs no CORS")
            break
    if release and any(_is_placeholder(o) for o in origins):
        problems.append("CORS_ALLOWED_ORIGINS still holds a <placeholder>")

    demo_ids = _items(env.get("PUBLIC_DEMO_BUSINESS_IDS", ""))
    for item in demo_ids:
        if _is_placeholder(item) and not release:
            continue
        try:
            UUID(item)
        except ValueError:
            problems.append("PUBLIC_DEMO_BUSINESS_IDS has an entry that is not a UUID")
            break
    if release and not demo_ids and not allow_no_demo:
        problems.append("PUBLIC_DEMO_BUSINESS_IDS is empty: seed the demo businesses and set their ids")

    for name in SECRET_SETTINGS:
        if name in env:
            problems.append(f"{name} must not be in the settings file: it comes from Secret Manager")
    return problems


def parse_env_file(text: str) -> dict[str, str]:
    """Read the flat ``KEY: "value"`` YAML that ``gcloud run deploy --env-vars-file`` accepts. No YAML library needed."""
    values: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r'([A-Z][A-Z0-9_]*):\s*(?:"([^"\\]*)"|\'([^\'\\]*)\')\s*(?:#.*)?', line)
        if not match:
            raise ConfigFileError(f'line {number}: expected KEY: "value"')
        key = match.group(1)
        if key in values:
            raise ConfigFileError(f"line {number}: {key} is set twice")
        values[key] = match.group(2) if match.group(2) is not None else match.group(3)
    return values


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    release = "--release" in args
    allow_no_demo = "--allow-no-demo" in args  # only before the demo businesses are seeded
    paths = [a for a in args if not a.startswith("--")]
    path = Path(paths[0]) if paths else DEFAULT_PATH
    try:
        env = parse_env_file(path.read_text(encoding="utf-8"))
    except (OSError, ConfigFileError) as exc:
        print(f"check_config: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    problems = check_settings(env, release=release, allow_no_demo=allow_no_demo)
    for problem in problems:
        print(f"check_config: {problem}", file=sys.stderr)
    if not problems:
        print(f"check_config: {path.name} passes{' (release mode)' if release else ''}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
