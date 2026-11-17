"""Smoke check of a deployed site (deployment spec, requirement 9.1). Reads only: no Nebius call, no write to the database.

    apps/contentbu/backend/.venv/bin/python deploy/smoke_check.py https://contentbu.web.app [--allow-no-demo]

1. ``GET /`` returns the PWA (an HTML page that links the manifest).
2. ``GET /api/demo-businesses`` answers 200 with a list; the list must not be empty unless ``--allow-no-demo`` (before seeding).
3. ``GET /api/businesses/<demo id>/ideas`` answers 200 for the first demo business.
4. A write without a token answers 401 (the request is refused before anything is read or stored).
5. ``GET /private-capture/`` returns the page.
"""
from __future__ import annotations

import json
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

    status, text = fetch(base, "/private-capture/")
    if status != 200 or "<html" not in text.lower() or "private capture" not in text.lower():
        problems.append(f"GET /private-capture/ -> {status}: not the page")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    urls = [a for a in args if not a.startswith("--")]
    if len(urls) != 1:
        print("usage: smoke_check.py <https://site> [--allow-no-demo]", file=sys.stderr)
        return 2
    problems = run_checks(urls[0], allow_no_demo="--allow-no-demo" in args)
    for problem in problems:
        print(f"smoke_check: {problem}", file=sys.stderr)
    if not problems:
        print(f"smoke_check: {urls[0]} passes")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
