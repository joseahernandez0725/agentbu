"""Check the assembled Hosting folders (``deploy/public/<site>``) before ``firebase deploy`` (deployment spec, requirements 2.6, 2.7, 2.8).

Fails when a folder holds:

* a Firebase configuration file (``firebase-config*.json``), a source map or an ``.env`` file;
* the App Check debug provider (``provider: "debug"``, in any quoting a minifier produces);
* test-only code of the private-capture page (the ``?fakes=`` switch);
* (ContentBu site only) no production App Check provider: both the PWA bundle and the private-capture page must carry the
  ``recaptcha-enterprise`` provider of the production configuration, so a build that silently found no configuration fails;
* no ``index.html``, or, for the ContentBu site, no ``private-capture/index.html``, ``sw.js`` or ``manifest.json``;
* (``main`` only) a Cache-Control rule in ``firebase.json`` that is missing, or conflicts, for an address of ``smoke_check.HEADER_CHECKS``.

Messages name the file and the rule, never file content.

Usage: ``python deploy/check_static.py [deploy/public]`` (exit 0 clean, 1 problems).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent / "public"
TEXT_SUFFIXES = {".js", ".mjs", ".json", ".html", ".css", ".webmanifest", ".txt", ".map"}
# provider: "debug" / "provider":"debug" / provider:`debug` (what a minifier writes for the config object)
DEBUG_PROVIDER = re.compile(r"""["'`]?provider["'`]?\s*:\s*["'`]debug["'`]""")
ENTERPRISE_PROVIDER = re.compile(r"""["'`]?provider["'`]?\s*:\s*["'`]recaptcha-enterprise["'`]""")
FAKES_SWITCH = re.compile(r"""\?fakes=|testFakes|fakesFor\b""")
SITES = ("contentbu", "agentbu", "supportbu")
CONTENTBU_REQUIRED = ("index.html", "private-capture/index.html", "sw.js", "manifest.json")


def check_site(site_dir: Path, *, required: tuple[str, ...] = ("index.html",), production_provider: bool = False) -> list[str]:
    problems: list[str] = []
    if production_provider:
        groups = {"the PWA": [], "private-capture": []}
        for path in site_dir.rglob("*.js"):
            rel = path.relative_to(site_dir).as_posix()
            groups["private-capture" if rel.startswith("private-capture/") else "the PWA"].append(path)
        for name, files in groups.items():
            if not any(ENTERPRISE_PROVIDER.search(f.read_text(encoding="utf-8", errors="replace")) for f in files):
                problems.append(f"{site_dir.name}: {name} has no recaptcha-enterprise App Check configuration (production file missing or not used)")
    for rel in required:
        if not (site_dir / rel).is_file():
            problems.append(f"{site_dir.name}: missing {rel}")
    for path in sorted(p for p in site_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(site_dir).as_posix()
        name = path.name
        if name.startswith("firebase-config"):
            problems.append(f"{site_dir.name}/{rel}: a Firebase configuration file must not be served")
        if name.endswith(".map"):
            problems.append(f"{site_dir.name}/{rel}: a source map must not be served")
        if name == ".env" or name.startswith(".env."):
            problems.append(f"{site_dir.name}/{rel}: an .env file must not be served")
        if path.suffix in TEXT_SUFFIXES and path.stat().st_size < 5_000_000:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if DEBUG_PROVIDER.search(text):
                problems.append(f"{site_dir.name}/{rel}: contains the App Check debug provider")
            if FAKES_SWITCH.search(text):
                problems.append(f"{site_dir.name}/{rel}: contains test-only code (the fakes switch)")
    return problems


def check_public(root: Path) -> list[str]:
    problems: list[str] = []
    for site in SITES:
        site_dir = root / site
        if not site_dir.is_dir():
            problems.append(f"{site}: folder is missing")
            continue
        problems += check_site(
            site_dir,
            required=CONTENTBU_REQUIRED if site == "contentbu" else ("index.html",),
            production_provider=site == "contentbu",
        )
    return problems


def _rule_pattern(rule: dict):
    """The matcher of a Hosting header ``source`` glob (the forms this repository uses: ``**`` any path, ``*`` one segment)."""
    parts = re.split(r"(\*\*|\*)", rule["source"])
    return re.compile("".join(".*" if p == "**" else "[^/]*" if p == "*" else re.escape(p) for p in parts)).fullmatch


def check_firebase_headers(config: dict) -> list[str]:
    """The Cache-Control rules of ``firebase.json`` against the address list of ``smoke_check.py``.
    Hosting matches a header rule against the address requested, not the file a rewrite serves (the documentation says "initial request
    URL"). When several rules match and set the same header, the documentation does not say which wins. The last one wins in the
    Hosting emulator and in a report on firebase-tools issue 9467, so this check applies that and the rules put the general ``**``
    first. The smoke check run against production after a release is the final proof."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import smoke_check  # the same list production is checked against after a release
    problems: list[str] = []
    sites = {entry["site"]: entry for entry in config.get("hosting", [])}
    for site, checks in smoke_check.HEADER_CHECKS.items():
        extra = [("/assets/index-0a1b2c3d.js", smoke_check.IMMUTABLE), ("/private-capture/assets/index-0a1b2c3d.js", smoke_check.IMMUTABLE)]
        for path, expected in checks + (extra if site == "contentbu" else []):
            seen = None
            for rule in sites.get(site, {}).get("headers", []):
                if "source" in rule and _rule_pattern(rule)(path):
                    for header in rule["headers"]:
                        if header["key"].lower() == "cache-control":
                            seen = header["value"]
            if seen != expected:
                problems.append(f"firebase.json [{site}] {path}: Cache-Control from the rules is {seen!r}, expected {expected!r}")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else DEFAULT_ROOT
    problems = check_public(root)
    config_path = Path(__file__).resolve().parents[1] / "firebase.json"
    if config_path.is_file():
        problems += check_firebase_headers(json.loads(config_path.read_text(encoding="utf-8")))
    for problem in problems:
        print(f"check_static: {problem}", file=sys.stderr)
    if not problems:
        print(f"check_static: {root} is clean")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
