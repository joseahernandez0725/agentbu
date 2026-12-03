"""Smoke check of a deployed site (deployment spec, requirement 9.1). Reads only: no Nebius call, no write to the database.

    apps/contentbu/backend/.venv/bin/python deploy/smoke_check.py https://contentbu.web.app [--allow-no-demo]

1. ``GET /`` returns the PWA (an HTML page that links the manifest).
2. ``GET /api/demo-businesses`` answers 200 with a list; the list must not be empty unless ``--allow-no-demo`` (before seeding).
3. ``GET /api/businesses/<demo id>/ideas`` answers 200 for the first demo business.
4. A write without a token answers 401 (the request is refused before anything is read or stored).
5. The retired standalone pages answer a 301 to https://filterbu.web.app (not followed): ``/private-capture``, ``/private-capture/`` and
   ``/private-capture/transactions.html``.
6. Cache-Control (``HEAD``) of the addresses people use: every HTML address is ``no-cache``, ``/sw.js`` and ``/manifest.json`` too, hashed
   assets stay ``public, max-age=31536000, immutable``, ``/logo.svg`` of agentbu is ``max-age=300``. The agentbu and supportbu sites are
   checked when ``--agentbu <url>`` and ``--supportbu <url>`` are given (``release.sh`` passes both). On supportbu that covers ``/``,
   ``/owner/`` and one hashed asset found in each page (immutable).
7. (``SECURITY_CHECKS`` is empty now: the only block that set security headers served the retired pages. The mechanism stays.)
8. ``GET /api/supportbu/health`` through the supportbu site answers ``{"app": "supportbu", "ok": true}``: the site's ``/api/**`` rewrite
   reaches the same service, which has the SupportBu app installed.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from uuid import uuid4

TIMEOUT_S = 60


def fetch(base: str, path: str, *, method: str = "GET", body: dict | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def run_checks(base: str, *, allow_no_demo: bool = False) -> list[str]:
    """Problems found (empty list: all passed). Each line names the check and what was seen, never a body."""
    problems: list[str] = []

    status, text = fetch(base, "/")
    if status != 200 or "<html" not in text.lower() or "manifest" not in text.lower():
        problems.append(f"GET / -> {status}: not the PWA page")

    status, text = fetch(base, "/api/demo-businesses")
    demos: list = []
    if status != 200:
        problems.append(f"GET /api/demo-businesses -> {status}")
    else:
        try:
            demos = json.loads(text)
            if not isinstance(demos, list):
                raise ValueError
        except ValueError:
            problems.append("GET /api/demo-businesses: the answer is not a list")
            demos = []
        else:
            if not demos and not allow_no_demo:
                problems.append("GET /api/demo-businesses: no demo business is listed")
    if demos:
        demo_id = str(demos[0].get("id", ""))
        status, _ = fetch(base, f"/api/businesses/{demo_id}/ideas")
        if status != 200:
            problems.append(f"GET /api/businesses/<demo>/ideas -> {status}")

    status, _ = fetch(base, f"/api/businesses/{uuid4()}/captures", method="POST", body={"content": "smoke check"})
    if status != 401:
        problems.append(f"POST /api/businesses/<id>/captures without a token -> {status}, expected 401")

    for path in RETIRED_PATHS:
        status, location = fetch_redirect(base, path)
        if status != 301 or location.rstrip("/") != FILTERBU_URL:
            problems.append(f"GET {path} -> {status} (Location {location!r}): expected a 301 to {FILTERBU_URL}")
    return problems


FILTERBU_URL = "https://filterbu.web.app"
# The old standalone pages of the contentbu site, now redirected (firebase.json "redirects").
RETIRED_PATHS = ("/private-capture", "/private-capture/", "/private-capture/transactions.html")


class _NoFollow(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # the 301 itself is the answer to read


def fetch_redirect(base: str, path: str) -> tuple[int, str]:
    """Status and Location of ``GET <path>`` without following a redirect (Location is an empty string when there is none)."""
    opener = urllib.request.build_opener(_NoFollow)
    try:
        with opener.open(urllib.request.Request(base.rstrip("/") + path), timeout=TIMEOUT_S) as response:
            return response.status, response.headers.get("Location", "")
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Location", "")


NO_CACHE = "no-cache"
IMMUTABLE = "public, max-age=31536000, immutable"
SHORT = "max-age=300"
# The addresses people really use, and the Cache-Control each must answer (firebase.json, "headers"). Every HTML response is no-cache:
# Hosting matches a header rule against the address requested, not against the file a rewrite serves, so a rule for "/index.html"
# does not reach "/" or "/ideas" (firebase.json has a "**" rule first, then the asset and logo rules); a cached index.html would ask for hashed assets that a later release removed.
HEADER_CHECKS: dict[str, list[tuple[str, str]]] = {
    "contentbu": [
        ("/", NO_CACHE), ("/index.html", NO_CACHE), ("/ideas", NO_CACHE), ("/capture/photo", NO_CACHE),
        ("/sw.js", NO_CACHE), ("/manifest.json", NO_CACHE),
    ],
    "agentbu": [("/", NO_CACHE), ("/index.html", NO_CACHE), ("/es/", NO_CACHE), ("/es/index.html", NO_CACHE), ("/logo.svg", SHORT)],
    "supportbu": [("/", NO_CACHE), ("/index.html", NO_CACHE), ("/owner/", NO_CACHE), ("/owner/index.html", NO_CACHE)],
    "reviewbu": [("/", NO_CACHE), ("/index.html", NO_CACHE)],
}
# Headers that must be present (by name, lower case) and, when a value is given, equal. Cache-Control is not here: it has its own list.
SECURITY_CHECKS: dict[str, list[tuple[str, dict[str, str | None]]]] = {}
# The pages of a site that carry a hashed asset, and the folder of that asset: one asset of each page is checked (immutable).
ASSET_PAGES: dict[str, list[tuple[str, str]]] = {
    "contentbu": [("/", "/assets/")],
    "supportbu": [("/", "/assets/"), ("/owner/", "/assets/")],
    "reviewbu": [("/", "/assets/")],
}
SUPPORTBU_HEALTH = {"app": "supportbu", "ok": True}
REVIEWBU_HEALTH = {"app": "reviewbu", "ok": True}


ASSET_LINK = re.compile(r"""["'](/assets/[^"'?#\s]+)""")


def head_headers(base: str, path: str) -> tuple[int, dict[str, str]]:
    """Status and headers (names in lower case) of ``HEAD <path>``."""
    request = urllib.request.Request(base.rstrip("/") + path, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}
    except urllib.error.HTTPError as error:
        return error.code, {k.lower(): v for k, v in error.headers.items()}


def head(base: str, path: str) -> tuple[int, str]:
    """Status and Cache-Control of ``HEAD <path>`` (an empty string when the header is missing)."""
    status, headers = head_headers(base, path)
    return status, headers.get("cache-control", "")


def check_header_value(path: str, status: int, seen: str, expected: str) -> str | None:
    """None when the answer is right, else one line naming the address and what was seen."""
    if status != 200:
        return f"HEAD {path} -> {status}, expected 200"
    directives = {part.strip().lower() for part in seen.split(",")}
    ok = directives == {d.strip() for d in expected.split(",")}
    return None if ok else f"HEAD {path}: Cache-Control is {seen!r}, expected {expected!r}"


def run_header_checks(site: str, base: str) -> list[str]:
    """Cache-Control of the addresses of one site (``contentbu``, ``agentbu`` or ``supportbu``) and one hashed asset of each page that
    has them (found in the pages themselves), which must stay immutable; then the security headers of ``SECURITY_CHECKS``."""
    problems: list[str] = []
    checks = list(HEADER_CHECKS[site])
    for page, prefix in ASSET_PAGES.get(site, []):
        status, text = fetch(base, page)
        links = [m for m in ASSET_LINK.findall(text) if m.startswith(prefix)]
        if status == 200 and links:
            checks.append((links[0], IMMUTABLE))
        else:
            problems.append(f"GET {page} -> {status}: no hashed asset under {prefix} to check")
    for path, expected in checks:
        status, seen = head(base, path)
        problem = check_header_value(path, status, seen, expected)
        if problem:
            problems.append(f"[{site}] {problem}")
    for path, wanted in SECURITY_CHECKS.get(site, []):
        status, headers = head_headers(base, path)
        if status != 200:
            problems.append(f"[{site}] HEAD {path} -> {status}, expected 200")
            continue
        for name, value in wanted.items():
            if not headers.get(name):
                problems.append(f"[{site}] HEAD {path}: the {name} header is missing")
            elif value is not None and headers[name].strip().lower() != value:
                problems.append(f"[{site}] HEAD {path}: {name} is {headers[name]!r}, expected {value!r}")
    return problems


def run_supportbu_checks(base: str) -> list[str]:
    """``GET /api/supportbu/health`` through the supportbu site answers the app's own name (no database, no token)."""
    status, text = fetch(base, "/api/supportbu/health")
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    if status != 200 or body != SUPPORTBU_HEALTH:
        return [f"[supportbu] GET /api/supportbu/health -> {status}: expected {json.dumps(SUPPORTBU_HEALTH)}"]
    return []


def run_reviewbu_checks(base: str) -> list[str]:
    """``GET /api/reviewbu/health`` through the reviewbu site answers the app's own name (no database, no token)."""
    status, text = fetch(base, "/api/reviewbu/health")
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    if status != 200 or body != REVIEWBU_HEALTH:
        return [f"[reviewbu] GET /api/reviewbu/health -> {status}: expected {json.dumps(REVIEWBU_HEALTH)}"]
    return []


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    others: dict[str, str] = {}
    urls: list[str] = []
    rest = iter(args)
    for arg in rest:
        if arg in ("--agentbu", "--supportbu", "--reviewbu"):
            others[arg[2:]] = next(rest, "")
        elif not arg.startswith("--"):
            urls.append(arg)
    if len(urls) != 1 or not all(others.values()):
        print("usage: smoke_check.py <https://contentbu-site> [--agentbu <https://site>] [--supportbu <https://site>] [--reviewbu <https://site>] [--allow-no-demo]", file=sys.stderr)
        return 2
    problems = run_checks(urls[0], allow_no_demo="--allow-no-demo" in args)
    problems += run_header_checks("contentbu", urls[0])
    for site, url in others.items():
        problems += run_header_checks(site, url)
        if site == "supportbu":
            problems += run_supportbu_checks(url)
        if site == "reviewbu":
            problems += run_reviewbu_checks(url)
    for problem in problems:
        print(f"smoke_check: {problem}", file=sys.stderr)
    if not problems:
        print(f"smoke_check: {urls[0]} passes")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
