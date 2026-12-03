"""Check the assembled Hosting folders (``deploy/public/<site>``) before ``firebase deploy`` (deployment spec, requirements 2.6, 2.7, 2.8).

Fails when a folder holds:

* a Firebase configuration file (``firebase-config*.json``), a source map or an ``.env`` file;
* the App Check debug provider (``provider: "debug"``, in any quoting a minifier produces);
* test-only code of the private-capture module (the ``?fakes=`` switch and its fakes, which the PWA bundles), and a reference to a
  source map in a script or a stylesheet;
* (ContentBu site only) no production App Check provider: the PWA bundle must carry the ``recaptcha-enterprise`` provider of the
  production configuration, so a build that silently found no configuration fails; a ``private-capture/`` folder (the old
  standalone pages are retired and redirected, they must not be served again);
* (SupportBu site only) no ``owner/index.html``; a customer bundle without the production provider and a build-time site key; an
  owner bundle that reaches the Firebase SDK (the owner's page loads no third-party script);
* no ``index.html``, or, for the ContentBu site, no ``sw.js`` or ``manifest.json``;
* (``main`` only) a Cache-Control rule in ``firebase.json`` that is missing, or conflicts, for an address of ``smoke_check.HEADER_CHECKS``, or a security header of ``smoke_check.SECURITY_CHECKS`` that no rule sets;
* (``main`` only) the contentbu site of ``firebase.json`` without a 301 redirect from ``/private-capture`` and ``/private-capture/**`` to
  https://filterbu.web.app, or with a rewrite or header rule that still serves those paths.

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
FAKES_SWITCH = re.compile(r"""\?fakes=|testFakes|fakesFor\b|txFakes|fakeTransaction(?:Model|Send)|fakeCloudSummary""")
# A script or stylesheet that points at a source map (the .map file itself is refused by name).
SOURCE_MAP_REFERENCE = re.compile(r"""(?m)^\s*(?://[#@]|/\*[#@])\s*sourceMappingURL=""")
SITES = ("contentbu", "agentbu", "supportbu", "reviewbu")
CONTENTBU_REQUIRED = ("index.html", "sw.js", "manifest.json")
# The retired standalone pages: firebase.json must redirect these (301) and nothing may serve them.
RETIRED_SOURCES = ("/private-capture", "/private-capture/**")
RETIRED_DESTINATION = "https://filterbu.web.app"
SUPPORTBU_REQUIRED = ("index.html", "owner/index.html")
# The ReviewBu page is the owner's alone: one entry, no stranger-facing page, so no App Check and no Firebase.
REVIEWBU_REQUIRED = ("index.html",)
# In a SupportBu build the page's configuration is inlined by Vite as `VITE_RECAPTCHA_SITE_KEY:<value>` (any quoting).
SITE_KEY = re.compile(r"""VITE_RECAPTCHA_SITE_KEY["'`]?\s*:\s*["'`][^"'`\s]+["'`]""")
# What only the Firebase SDK and the reCAPTCHA provider bring: the owner's page must reach none of it.
FIREBASE_MARKERS = ("firebaseappcheck.googleapis.com", "firebaseinstallations.googleapis.com", "ReCaptchaEnterpriseProvider", "recaptcha/enterprise.js")
PAGE_SCRIPTS = re.compile(r"""<(?:script|link)\b[^>]*?(?:src|href)=["']([^"']+\.m?js)["']""")
JS_IMPORTS = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)["'`](\.{1,2}/[^"'`]+\.m?js)["'`]""")


def check_site(site_dir: Path, *, required: tuple[str, ...] = ("index.html",), production_provider: bool = False) -> list[str]:
    problems: list[str] = []
    if production_provider:
        if not any(ENTERPRISE_PROVIDER.search(f.read_text(encoding="utf-8", errors="replace")) for f in site_dir.rglob("*.js")):
            problems.append(f"{site_dir.name}: the PWA has no recaptcha-enterprise App Check configuration (production file missing or not used)")
        if (site_dir / "private-capture").exists():
            problems.append(f"{site_dir.name}: private-capture/ must not be served (the standalone pages are retired and redirected)")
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
            if path.suffix in {".js", ".mjs", ".css"} and SOURCE_MAP_REFERENCE.search(text):
                problems.append(f"{site_dir.name}/{rel}: refers to a source map")
    return problems


def reachable_scripts(site_dir: Path, page: str) -> list[Path]:
    """The script files a page loads: its ``<script src>`` and ``<link href>`` files, and every file those import (static or dynamic)."""
    html = site_dir / page
    found: list[Path] = []
    todo = [(site_dir / m.lstrip("/")) for m in PAGE_SCRIPTS.findall(html.read_text(encoding="utf-8", errors="replace"))]
    while todo:
        path = todo.pop()
        if path in found or not path.is_file():
            continue
        found.append(path)
        for ref in JS_IMPORTS.findall(path.read_text(encoding="utf-8", errors="replace")):
            todo.append((path.parent / ref).resolve())
    return found


def check_supportbu(site_dir: Path) -> list[str]:
    """The checks that are specific to the SupportBu page (the generic ones run in ``check_site``). Skipped parts are named by
    ``check_site``'s missing-file messages."""
    problems: list[str] = []
    name = site_dir.name
    if (site_dir / "index.html").is_file():
        customer = reachable_scripts(site_dir, "index.html")
        texts = [f.read_text(encoding="utf-8", errors="replace") for f in customer]
        if not any("recaptcha-enterprise" in t for t in texts):
            problems.append(f"{name}: the customer bundle has no recaptcha-enterprise App Check provider")
        if not any(SITE_KEY.search(t) for t in texts):
            problems.append(f"{name}: the customer bundle has no reCAPTCHA site key (production file missing or not used)")
    if (site_dir / "owner/index.html").is_file():
        for file in reachable_scripts(site_dir, "owner/index.html"):
            rel = file.relative_to(site_dir).as_posix()
            if file.name.lower().startswith("firebase"):
                problems.append(f"{name}/{rel}: the owner page must not load the Firebase SDK")
            elif any(marker in file.read_text(encoding="utf-8", errors="replace") for marker in FIREBASE_MARKERS):
                problems.append(f"{name}/{rel}: the owner page's bundle contains Firebase SDK code")
    return problems


def check_reviewbu(site_dir: Path) -> list[str]:
    """The checks that are specific to the ReviewBu page: it is the owner's page only, so it must not load the Firebase SDK or reach
    any App Check code (the generic checks run in ``check_site``)."""
    problems: list[str] = []
    name = site_dir.name
    if (site_dir / "index.html").is_file():
        for file in reachable_scripts(site_dir, "index.html"):
            rel = file.relative_to(site_dir).as_posix()
            if file.name.lower().startswith("firebase"):
                problems.append(f"{name}/{rel}: the owner page must not load the Firebase SDK")
            elif any(marker in file.read_text(encoding="utf-8", errors="replace") for marker in FIREBASE_MARKERS):
                problems.append(f"{name}/{rel}: the owner page's bundle contains Firebase SDK code")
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
            required={"contentbu": CONTENTBU_REQUIRED, "supportbu": SUPPORTBU_REQUIRED, "reviewbu": REVIEWBU_REQUIRED}.get(site, ("index.html",)),
            production_provider=site == "contentbu",
        )
        if site == "supportbu":
            problems += check_supportbu(site_dir)
        if site == "reviewbu":
            problems += check_reviewbu(site_dir)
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
        # One hashed asset for each page of the site that has them (the same list the smoke check follows).
        extra = [(prefix + "index-0a1b2c3d.js", smoke_check.IMMUTABLE) for _, prefix in smoke_check.ASSET_PAGES.get(site, [])]
        for path, expected in checks + extra:
            seen = None
            for rule in sites.get(site, {}).get("headers", []):
                if "source" in rule and _rule_pattern(rule)(path):
                    for header in rule["headers"]:
                        if header["key"].lower() == "cache-control":
                            seen = header["value"]
            if seen != expected:
                problems.append(f"firebase.json [{site}] {path}: Cache-Control from the rules is {seen!r}, expected {expected!r}")
        for path, wanted in smoke_check.SECURITY_CHECKS.get(site, []):
            seen_headers: dict[str, str] = {}
            for rule in sites.get(site, {}).get("headers", []):
                if "source" in rule and _rule_pattern(rule)(path):
                    seen_headers.update({h["key"].lower(): h["value"] for h in rule["headers"]})
            for name, value in wanted.items():
                if not seen_headers.get(name):
                    problems.append(f"firebase.json [{site}] {path}: no {name} header in the rules")
                elif value is not None and seen_headers[name].strip().lower() != value:
                    problems.append(f"firebase.json [{site}] {path}: {name} from the rules is {seen_headers[name]!r}, expected {value!r}")
    return problems


def check_firebase_redirects(config: dict) -> list[str]:
    """The contentbu site must send ``/private-capture`` and ``/private-capture/**`` to filterbu with a 301, and nothing in its rewrites or
    headers may still serve those paths (a rewrite or header rule left behind would be dead config that hides a broken redirect)."""
    problems: list[str] = []
    site = next((e for e in config.get("hosting", []) if e.get("site") == "contentbu"), {})
    redirects = {r.get("source"): r for r in site.get("redirects", [])}
    for source in RETIRED_SOURCES:
        rule = redirects.get(source)
        if rule is None:
            problems.append(f"firebase.json [contentbu]: no redirect for {source}")
        elif rule.get("type") != 301 or rule.get("destination") != RETIRED_DESTINATION:
            problems.append(f"firebase.json [contentbu]: {source} must redirect with 301 to {RETIRED_DESTINATION}, found {rule.get('type')} to {rule.get('destination')}")
    for kind in ("rewrites", "headers"):
        for rule in site.get(kind, []):
            if str(rule.get("source", "")).startswith("/private-capture"):
                problems.append(f"firebase.json [contentbu]: a {kind[:-1]} rule for {rule['source']} is left behind")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else DEFAULT_ROOT
    problems = check_public(root)
    config_path = Path(__file__).resolve().parents[1] / "firebase.json"
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8"))
        problems += check_firebase_headers(config) + check_firebase_redirects(config)
    for problem in problems:
        print(f"check_static: {problem}", file=sys.stderr)
    if not problems:
        print(f"check_static: {root} is clean")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
