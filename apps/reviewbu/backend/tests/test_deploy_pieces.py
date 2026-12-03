"""ReviewBu's deploy pieces (written for Team A's review; no cloud command is run): the image, the Hosting site, the static checks, the smoke
check and the release script. Reads files only."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from app_support import REPO

DEPLOY = REPO / "deploy"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"_rb_{name}", DEPLOY / f"{name}.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    import sys

    sys.modules[spec.name] = module  # type: ignore[union-attr]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


check_static = load("check_static")
smoke_check = load("smoke_check")
SITES = {entry["site"]: entry for entry in json.loads((REPO / "firebase.json").read_text("utf-8"))["hosting"]}


def test_the_image_installs_the_app_with_the_base_in_the_one_pip_command():
    docker = (DEPLOY / "backend.Dockerfile").read_text("utf-8")
    assert "COPY apps/reviewbu/backend/pyproject.toml apps/reviewbu/backend/pyproject.toml" in docker
    assert "COPY apps/reviewbu/backend/reviewbu apps/reviewbu/backend/reviewbu" in docker
    install = next(line for line in docker.splitlines() if line.startswith("RUN pip install"))
    assert "./agentbu/backend" in install and "./apps/reviewbu/backend" in install


def test_the_hosting_site_has_its_folder_the_api_rewrite_to_the_same_service_and_the_cache_rules_of_an_owner_page():
    site = SITES["reviewbu"]
    assert site["public"] == "deploy/public/reviewbu"
    api = next(r for name, e in SITES.items() if name != "reviewbu" for r in e.get("rewrites", []) if r["source"] == "/api/**")
    assert site["rewrites"] == [api, {"source": "**", "destination": "/index.html"}]
    rules = {h["source"]: h["headers"][0]["value"] for h in site["headers"]}
    assert site["headers"][0]["source"] == "**" and rules["**"] == "no-cache" and rules["/index.html"] == "no-cache"
    assert rules["/assets/**"] == "public, max-age=31536000, immutable"
    assert "redirects" not in site


def test_the_firebase_header_rules_agree_with_the_smoke_checks_addresses():
    assert check_static.check_firebase_headers(json.loads((REPO / "firebase.json").read_text("utf-8"))) == []


def _site(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "reviewbu"
    for rel, content in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(content, encoding="utf-8")
    return root


PAGE = '<script type="module" src="/assets/index-0a1b2c3d.js"></script>'


def _problems(site: Path) -> list[str]:
    return check_static.check_site(site, required=check_static.REVIEWBU_REQUIRED) + check_static.check_reviewbu(site)


def test_a_clean_build_passes_and_the_page_is_a_listed_site():
    assert "reviewbu" in check_static.SITES
    assert _problems(_site(Path(pytest.importorskip("tempfile").mkdtemp()), {"index.html": PAGE, "assets/index-0a1b2c3d.js": "console.log(1)"})) == []


@pytest.mark.parametrize("files,expect", [
    ({}, "missing index.html"),
    ({"index.html": PAGE, "assets/index-0a1b2c3d.js": "x", "firebase-config.json": "{}"}, "must not be served"),
    ({"index.html": PAGE, "assets/index-0a1b2c3d.js": "x", "assets/a.js.map": "{}"}, "source map"),
    ({"index.html": PAGE, "assets/index-0a1b2c3d.js": "import 'x'; const u='https://firebaseappcheck.googleapis.com'"}, "Firebase SDK code"),
    ({"index.html": '<script type="module" src="/assets/firebase-1.js"></script>', "assets/firebase-1.js": "x"}, "must not load the Firebase SDK"),
])
def test_the_static_check_refuses_what_must_not_ship(tmp_path, files, expect):
    assert any(expect in p for p in _problems(_site(tmp_path, files)))


def test_the_public_check_looks_at_the_reviewbu_folder_too(tmp_path):
    problems = check_static.check_public(tmp_path)
    assert "reviewbu: folder is missing" in problems


def test_the_build_script_builds_and_copies_the_page_and_still_ends_with_the_check():
    script = (DEPLOY / "build_static.sh").read_text("utf-8")
    assert '"$OUT/reviewbu"' in script
    assert 'cd "$ROOT/apps/reviewbu/web" && npm run build' in script
    assert 'cp -R "$ROOT/apps/reviewbu/web/dist/." "$OUT/reviewbu/"' in script
    assert "reviewbu/web/firebase-config" not in script  # the page needs no production configuration file
    assert script.rstrip().endswith('check_static.py" "$OUT"')


def test_the_smoke_check_knows_the_site_its_headers_its_asset_page_and_its_health_route():
    assert smoke_check.HEADER_CHECKS["reviewbu"] == [("/", smoke_check.NO_CACHE), ("/index.html", smoke_check.NO_CACHE)]
    assert smoke_check.ASSET_PAGES["reviewbu"] == [("/", "/assets/")]
    assert smoke_check.REVIEWBU_HEALTH == {"app": "reviewbu", "ok": True}


@pytest.mark.parametrize("status,text,bad", [
    (200, json.dumps({"app": "reviewbu", "ok": True}), False),
    (200, json.dumps({"app": "other", "ok": True}), True),
    (404, "", True),
    (200, "<html>", True),
])
def test_the_health_check_accepts_only_the_apps_own_answer(monkeypatch, status, text, bad):
    seen = []
    monkeypatch.setattr(smoke_check, "fetch", lambda base, path: (seen.append(path), (status, text))[1])
    problems = smoke_check.run_reviewbu_checks("https://x")
    assert seen == ["/api/reviewbu/health"] and bool(problems) is bad


def test_the_smoke_check_takes_a_reviewbu_url_and_the_release_script_passes_it():
    assert "--reviewbu" in (DEPLOY / "smoke_check.py").read_text("utf-8")
    release = (DEPLOY / "release.sh").read_text("utf-8")
    assert '--reviewbu "https://reviewbu.web.app"' in release
