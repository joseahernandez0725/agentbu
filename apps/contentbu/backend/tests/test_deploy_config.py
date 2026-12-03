"""Deployment spec, tasks 2 and 4 to 6: the settings check, the secret scan and the files that build and host the app.

Pure code and files: no test here calls Google Cloud, Firebase, Nebius or a database.
"""
from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from repo_paths import DEPLOY, REPO, load_deploy_module

# The other app of the repository, read from apps/ and never written here: an app's backend names no other app.
# Found by what it has (a customer page with its own App Check configuration file), not by its place in a sorted list, so adding
# another app does not change which one these tests look at. The other apps are checked by the loop over every app further down.
_OTHER_APPS = sorted({p.name for p in (REPO / "apps").iterdir() if p.is_dir() and not p.name.startswith(".")} - {"contentbu"})
OTHER_APP = next(name for name in _OTHER_APPS if (REPO / "apps" / name / "web" / "firebase-config.production.example.json").is_file())
check_config = load_deploy_module("check_config")
scan_secrets = load_deploy_module("scan_secrets")

# ---------------------------------------------------------------------------------------------------------------------
# D1: the settings check rejects exactly the settings that break the host, CORS or demo-id rules.
# ---------------------------------------------------------------------------------------------------------------------

HOSTS = ["contentbu-api-123.us-west1.run.app", "other.example.com", "*", "*.example.com", "", "<run.app host>"]
ORIGINS = [
    "chrome-extension://abcdefghijklmnop",
    "https://contentbu.web.app",
    "https://agentbu.firebaseapp.com",
    "https://contentbu-api-123.us-west1.run.app",
    "https://elsewhere.example.org",
    "*",
    "",
]
BAD_ID = "junk-not-a-business-id"
IDS = st.one_of(st.builds(lambda: str(uuid4())), st.just(BAD_ID), st.just("<demo id>"), st.just(""))


def _expected_to_fail(hosts: list[str], origins: list[str], ids: list[str]) -> bool:
    """The rules of requirements 6.2 to 6.4, restated without calling the code under test."""
    hosts = [h for h in hosts if h]
    origins = [o for o in origins if o]
    ids = [i for i in ids if i]
    if not hosts or any("*" in h for h in hosts):
        return True
    if any("*" in o for o in origins):
        return True
    own = {h for h in hosts if not h.startswith("<")}
    for origin in origins:
        host = origin.split("://", 1)[-1].split("/", 1)[0]
        if host in own or host.endswith((".web.app", ".firebaseapp.com")):
            return True
    for item in ids:
        if item.startswith("<"):
            continue
        try:
            UUID(item)
        except ValueError:
            return True
    return False


# Feature: deployment, Property D1: production settings are rejected exactly when they break the host, CORS or demo-id rules
# Validates: Requirements 6.2, 6.3, 6.4
@settings(max_examples=300, deadline=None)
@given(
    hosts=st.lists(st.sampled_from(HOSTS), max_size=4),
    origins=st.lists(st.sampled_from(ORIGINS), max_size=4),
    ids=st.lists(IDS, max_size=4),
)
def test_d1_settings_are_rejected_exactly_when_a_rule_is_broken(hosts, origins, ids):
    env = {
        "MCP_ALLOWED_HOSTS": ",".join(hosts),
        "CORS_ALLOWED_ORIGINS": ",".join(origins),
        "PUBLIC_DEMO_BUSINESS_IDS": ",".join(ids),
    }
    problems = check_config.check_settings(env)
    assert bool(problems) == _expected_to_fail(hosts, origins, ids)
    # A message names the setting and never repeats a value.
    for problem in problems:
        assert problem.split(" ", 1)[0] in env or problem.split(" ", 1)[0] in check_config.SECRET_SETTINGS
        assert BAD_ID not in problem


@settings(max_examples=100, deadline=None)
@given(secret=st.sampled_from(["NEBIUS_API_KEY", "DATABASE_URL"]), value=st.text(min_size=1, max_size=30))
def test_d1_a_secret_in_the_settings_file_is_refused_and_never_printed(secret, value):
    env = {"MCP_ALLOWED_HOSTS": "a.example.com", secret: value}
    problems = check_config.check_settings(env)
    assert problems and all(secret in p for p in problems)
    assert not any(len(value) > 3 and value in p for p in problems)


def test_the_release_mode_refuses_placeholders_and_an_empty_demo_list():
    env = {"MCP_ALLOWED_HOSTS": "<run.app host>", "CORS_ALLOWED_ORIGINS": "", "PUBLIC_DEMO_BUSINESS_IDS": ""}
    assert check_config.check_settings(env) == []
    problems = check_config.check_settings(env, release=True)
    assert any(p.startswith("MCP_ALLOWED_HOSTS") for p in problems)
    assert any(p.startswith("PUBLIC_DEMO_BUSINESS_IDS") for p in problems)
    ok = {"MCP_ALLOWED_HOSTS": "x-1.us-west1.run.app", "PUBLIC_DEMO_BUSINESS_IDS": str(uuid4())}
    assert check_config.check_settings(ok, release=True) == []


def test_the_real_settings_file_parses_and_passes_and_holds_no_secret():
    env = check_config.parse_env_file((DEPLOY / "service.env.yaml").read_text("utf-8"))
    assert check_config.check_settings(env) == []
    for name in (
        "MCP_ALLOWED_HOSTS", "CORS_ALLOWED_ORIGINS", "PUBLIC_DEMO_BUSINESS_IDS", "RATE_LIMIT_CAPTURES_PER_HOUR",
        "RATE_LIMIT_GENERATIONS_PER_HOUR", "CAPTURE_MAX_CONTENT_CHARS", "CAPTURE_MAX_SOURCES", "PHOTO_STORE",
        "PHOTO_MAX_BYTES",
    ):
        assert name in env, name
    assert env["PHOTO_STORE"] == "db"
    assert not set(env) & set(check_config.SECRET_SETTINGS)


def test_the_public_demo_list_is_demo_home_repairs_only():
    """A view-only visitor cannot capture, so a demo business with no ideas (ContaBu) must not be listed."""
    env = check_config.parse_env_file((DEPLOY / "service.env.yaml").read_text("utf-8"))
    ids = [i.strip() for i in env["PUBLIC_DEMO_BUSINESS_IDS"].split(",") if i.strip()]
    assert ids == ["a082d7db-af20-4f70-9c64-59213254d5bf"]
    # The public routes serve the same demo business.
    assert env["PUBLIC_BUSINESS_IDS"] == ids[0]


def test_a_malformed_settings_file_is_a_clean_error():
    with pytest.raises(check_config.ConfigFileError):
        check_config.parse_env_file("not a map")
    with pytest.raises(check_config.ConfigFileError):
        check_config.parse_env_file('A: "1"\nA: "2"')


def test_the_settings_in_the_file_are_the_names_the_backend_reads():
    """A misspelled setting would be ignored silently by the backend (extra="ignore"), so compare with the settings classes."""
    from contentbu.config import ContentBuSettings

    env = check_config.parse_env_file((DEPLOY / "service.env.yaml").read_text("utf-8"))
    assert set(env) <= set(ContentBuSettings.model_fields)


# ---------------------------------------------------------------------------------------------------------------------
# D3: the secret scanner.
# ---------------------------------------------------------------------------------------------------------------------


def _fake_token() -> str:
    return "cbt_" + "ab" * 16 + "_" + "cd" * 32


def _fake_url() -> str:
    return "postgresql+asyncpg://" + "user" + ":" + "password" + "@host/db"


def test_d3_the_scanner_flags_a_database_url_and_a_token_and_ignores_env_example(tmp_path):
    (tmp_path / "notes.md").write_text(f"connect with {_fake_url()}\n", "utf-8")
    (tmp_path / "config.py").write_text(f'TOKEN = "{_fake_token()}"\n', "utf-8")
    (tmp_path / ".env.example").write_text(f"DATABASE_URL={_fake_url()}\nTOKEN={_fake_token()}\n", "utf-8")
    (tmp_path / "clean.txt").write_text("nothing to see\n", "utf-8")
    findings = scan_secrets.scan(tmp_path)
    kinds = {(f.path, f.kind) for f in findings}
    assert ("notes.md", "database-url-with-password") in kinds and ("config.py", "cbt-token") in kinds
    assert {f.path for f in findings} == {"notes.md", "config.py"}  # .env.example and clean.txt are not findings
    # Findings carry the place and the kind, never the matched text.
    for finding in findings:
        assert _fake_token() not in str(finding) and "asyncpg" not in str(finding) and "host/db" not in str(finding)


def test_d3_an_env_file_is_a_finding_and_is_not_read(tmp_path):
    (tmp_path / ".env").write_text("A=1\n", "utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / ".env.production").write_text("B=2\n", "utf-8")
    assert {(f.path, f.kind) for f in scan_secrets.scan(tmp_path)} == {(".env", "env-file"), ("sub/.env.production", "env-file")}


@pytest.mark.parametrize(
    "text",
    [
        "postgresql+asyncpg://USER:PASSWORD@HOST/DB",
        "postgresql+asyncpg://user:<password>@host/db",
        "postgresql+asyncpg://user:${DB_PASSWORD}@host/db",
        "postgresql+asyncpg://u:p@h/db",
        "postgresql+asyncpg://user@/db?host=/cloudsql/x",
    ],
)
def test_d3_placeholders_are_not_findings(tmp_path, text):
    (tmp_path / "doc.md").write_text(text + "\n", "utf-8")
    assert scan_secrets.scan(tmp_path) == []


@settings(max_examples=100, deadline=None)
@given(
    user=st.from_regex(r"[a-z]{3,10}", fullmatch=True),
    password=st.from_regex(r"[A-Za-z0-9]{8,30}", fullmatch=True).filter(lambda p: not p.isupper()),
)
def test_d3_any_database_url_with_a_real_looking_password_is_flagged(user, password):
    line = f"url = 'postgresql+asyncpg://{user}:{password}@h.example.com/db'"
    assert any(pattern.search(line) for kind, pattern in scan_secrets.PATTERNS if kind == "database-url-with-password")


def test_the_repository_itself_is_clean():
    assert scan_secrets.scan(REPO) == []


# ---------------------------------------------------------------------------------------------------------------------
# Task 3: the database check script (the URL form; the connection part is run by the owner on the provider).
# ---------------------------------------------------------------------------------------------------------------------

check_database = load_deploy_module("check_database")
NEON_OK = "postgresql+asyncpg://neondb_owner:PASSWORD@ep-quiet-sky-123456.us-west-2.aws.neon.tech/contentbu_check?ssl=require"


def test_a_direct_neon_url_with_ssl_require_passes_the_form_check():
    assert check_database.inspect_url(NEON_OK).problems == []


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        (NEON_OK.replace("postgresql+asyncpg", "postgresql"), "postgresql+asyncpg"),
        (NEON_OK.replace("contentbu_check", "contentbu"), "_check"),
        (NEON_OK.replace("?ssl=require", "?sslmode=require"), "sslmode"),
        (NEON_OK.replace("?ssl=require", "?ssl=require&channel_binding=require"), "channel_binding"),
        (NEON_OK.replace("ep-quiet-sky-123456", "ep-quiet-sky-123456-pooler"), "pooled"),
        (NEON_OK.replace("?ssl=require", ""), "ssl=require"),
    ],
)
def test_each_wrong_url_form_is_named_without_echoing_the_url(raw, fragment):
    problems = check_database.inspect_url(raw).problems
    assert any(fragment in p for p in problems), problems
    assert not any("PASSWORD" in p or "neon.tech" in p for p in problems)


def test_a_value_that_is_not_a_url_is_reported_without_echo():
    problems = check_database.inspect_url("this is not a url PASSWORD-ish").problems
    assert problems and not any("PASSWORD" in p for p in problems)


def test_the_server_version_is_read_as_a_major_number():
    assert check_database.parse_major("18.6 (Ubuntu 18.6-0ubuntu0.26.04.1)") == 18
    assert check_database.parse_major("16.4") == 16


# ---------------------------------------------------------------------------------------------------------------------
# D4: the image build context and the Dockerfile (task 4).
# ---------------------------------------------------------------------------------------------------------------------
import re  # noqa: E402


def _ignore_rules(path):
    rules = []
    for raw in path.read_text("utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and not line.startswith("#!"):
            rules.append(line)
    return rules


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    """Docker's ignore syntax: ``*`` and ``?`` stay inside one path segment, ``**`` spans segments, patterns start at the root."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += r"[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += r"[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile(out)


def is_ignored(rules: list[str], relative_path: str) -> bool:
    """The last rule that matches the path or one of its parent folders wins; ``!`` re-includes."""
    parts = relative_path.split("/")
    ignored = False
    for rule in rules:
        negate = rule.startswith("!")
        regex = _pattern_regex(rule.lstrip("!").lstrip("/"))
        if any(regex.fullmatch("/".join(parts[: n + 1])) for n in range(len(parts))):
            ignored = not negate
    return ignored


MUST_STAY_OUT = [
    ".env", "agentbu/backend/.env", "apps/contentbu/backend/.env", ".env.production",
    "apps/contentbu/private-capture/firebase-config.local.json", "anything/deep/settings.local.json",
    ".git/config", ".kiro/specs/deployment/design.md", ".local/screenshots/a.png", "docs/kiro-log.md",
    "agentbu/backend/tests/test_models.py", "apps/contentbu/backend/tests/test_fakes.py",
    "apps/contentbu/web/package.json", "apps/contentbu/web/node_modules/x/index.js",
    "apps/contentbu/private-capture/src/config.ts", "apps/contentbu/backend/.venv/bin/python",
    "agentbu/industries/construction/businesses/master-of-the-fixes/profile.json",
    "agentbu/industries/professional-services/businesses/contabu/profile.json",
    "apps/contentbu/backend/.local/industries/construction/businesses/x/profile.json",
    "agentbu/backend/agentbu/__pycache__/x.cpython-314.pyc",
    f"apps/{OTHER_APP}/web/package.json", f"apps/{OTHER_APP}/web/src/main.tsx", f"apps/{OTHER_APP}/scripts/support_check.py",
    f"apps/{OTHER_APP}/backend/tests/test_owner.py", f"apps/{OTHER_APP}/backend/.venv/bin/python",
]
MUST_GO_IN = [
    "agentbu/backend/pyproject.toml", "agentbu/backend/agentbu/api/app.py", "agentbu/backend/alembic.ini",
    "agentbu/backend/alembic/env.py", "apps/contentbu/backend/pyproject.toml", "apps/contentbu/backend/contentbu/plugin.py",
    "agentbu/industries/construction/industry.py", "agentbu/industries/professional-services/industry.py",
    "apps/contentbu/industries/construction/pack.py", "apps/contentbu/industries/construction/prompts/post.j2",
    ".env.example",
    f"apps/{OTHER_APP}/backend/pyproject.toml", f"apps/{OTHER_APP}/backend/{OTHER_APP}/plugin.py",
    f"apps/{OTHER_APP}/backend/{OTHER_APP}/api/public.py",
]


@pytest.mark.parametrize("name", [".dockerignore", ".gcloudignore"])
def test_d4_the_ignore_files_keep_secrets_and_business_data_out(name):
    rules = _ignore_rules(REPO / name)
    if name == ".gcloudignore":  # gcloud adds the .gitignore rules itself (`#!include:.gitignore`)
        rules = [*_ignore_rules(REPO / ".gitignore"), *rules]
    leaked = [p for p in MUST_STAY_OUT if not is_ignored(rules, p)]
    assert leaked == [], f"{name} lets these into the build: {leaked}"


@pytest.mark.parametrize("name", [".dockerignore", ".gcloudignore"])
def test_d4_the_ignore_files_do_not_drop_what_the_image_needs(name):
    rules = _ignore_rules(REPO / name)
    dropped = [p for p in MUST_GO_IN if is_ignored(rules, p) and p != ".env.example"]
    assert dropped == []
    assert not is_ignored(rules, ".env.example")
    assert not is_ignored(rules, "deploy/backend.Dockerfile") and not is_ignored(rules, "deploy/cloudbuild.yaml")


def _dockerfile_lines():
    text = (DEPLOY / "backend.Dockerfile").read_text("utf-8")
    text = re.sub(r"\\\n", " ", text)  # join continued lines
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def test_d4_the_dockerfile_copies_only_named_safe_paths_that_exist():
    forbidden = (".env", ".kiro", ".local", "apps/contentbu/web", f"apps/{OTHER_APP}/web", f"apps/{OTHER_APP}/scripts", "private-capture", "tests", ".git", "docs", "businesses")
    copies = [line for line in _dockerfile_lines() if line.startswith("COPY ") and "--from=" not in line]
    assert copies
    for line in copies:
        *sources, _dest = line.split()[1:]
        for source in sources:
            assert (REPO / source).exists(), f"{source} does not exist"
            assert not any(part in source for part in forbidden), f"{source} must not be copied"
            assert source not in {".", "./", "*"}


def test_d4_the_dockerfile_installs_all_three_packages_without_dev_extra_and_runs_as_non_root():
    lines = _dockerfile_lines()
    installs = [line for line in lines if "pip install" in line]
    paths = ("./agentbu/backend", "./apps/contentbu/backend", f"./apps/{OTHER_APP}/backend")
    for path in paths:
        assert any(path in line for line in installs), path
    assert not any("[dev]" in line or "-e " in line for line in installs)
    # The base first (one RUN may hold all three; the base is then listed first, then the apps).
    install = next(line for line in installs if "./agentbu/backend" in line)
    assert install.index(paths[0]) < install.index(paths[1]) and install.index(paths[0]) < install.index(paths[2])
    # The other app's package and its project file are copied before the install, like ContentBu's.
    copies = [line for line in lines if line.startswith("COPY ")]
    assert any(f"apps/{OTHER_APP}/backend/pyproject.toml" in line for line in copies)
    assert any(f"apps/{OTHER_APP}/backend/{OTHER_APP} " in line + " " for line in copies)
    users = [line for line in lines if line.startswith("USER ")]
    assert users and users[-1].split()[1] not in {"root", "0"}
    assert lines[-1].startswith("CMD") and "agentbu.api.app:create_default_app" in lines[-1]
    assert "--factory" in lines[-1] and "--no-access-log" in lines[-1] and "PORT" in lines[-1]
def test_d4_the_image_names_both_industry_folders_and_the_migrations_folder():
    text = (DEPLOY / "backend.Dockerfile").read_text("utf-8")
    assert "AGENTBU_INDUSTRIES_DIR=/srv/agentbu/industries" in text
    assert "CONTENTBU_INDUSTRIES_DIR=/srv/apps/contentbu/industries" in text
    assert "COPY agentbu/backend/alembic.ini" in text and "COPY agentbu/backend/alembic " in text


def test_d4_cloud_build_builds_that_dockerfile_from_the_repository_root():
    text = (DEPLOY / "cloudbuild.yaml").read_text("utf-8")
    assert "--file=deploy/backend.Dockerfile" in text and re.search(r"^\s+- \.$", text, re.M)
    assert "us-west1-docker.pkg.dev/contentbu-73210/contentbu" in text


# ---------------------------------------------------------------------------------------------------------------------
# D7 and the private seed folder (task 5).
# ---------------------------------------------------------------------------------------------------------------------
import shutil  # noqa: E402

from agentbu.seed import SeedError, main as seed_main, read_seed_file  # noqa: E402
from repo_paths import INDUSTRIES  # noqa: E402

PUBLIC_DEMOS = [("professional-services", "contabu"), ("construction", "demo-home-repairs")]


@pytest.mark.parametrize(("industry", "business"), PUBLIC_DEMOS)
def test_d7_the_public_demo_profiles_validate_and_hold_no_todo_marker(industry, business):
    seed = read_seed_file(industry, business, INDUSTRIES)  # raises on a TODO marker or an invalid rule value
    assert seed.profile.name
    assert "TODO(owner)" not in (INDUSTRIES / industry / "businesses" / business / "profile.json").read_text("utf-8")


def test_d7_the_fictional_demo_has_no_real_contact_data():
    raw = (INDUSTRIES / "construction/businesses/demo-home-repairs/profile.json").read_text("utf-8")
    profile = json.loads(raw)["profile"]
    assert profile["business_facts"]["phone"].startswith("(555) 555-01")  # 555-0100 to 555-0199 are reserved for fiction
    assert profile["rule_data"]["license_number"] == "0000000"
    assert "@" not in raw and "http" not in raw


def test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file(monkeypatch, capsys):
    from agentbu.config import get_settings

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://unused/unused")  # refused before any connection is made
    monkeypatch.setenv("NEBIUS_API_KEY", "not-a-real-key")
    get_settings.cache_clear()
    try:
        code = seed_main(["--industry", "construction", "--business", "master-of-the-fixes", "--industries-dir", str(INDUSTRIES)])
    finally:
        get_settings.cache_clear()
    err = capsys.readouterr().err
    assert code == 1
    assert "master-of-the-fixes/profile.json" in err and "TODO markers" in err
    assert "your contractor license number" not in err  # paths only


def test_a_private_folder_with_a_copied_industry_file_and_a_filled_profile_seeds_like_the_repository(tmp_path):
    """The owner's layout: AGENTBU_INDUSTRIES_DIR=<folder> needs the industry's own industry.py next to businesses/."""
    private = tmp_path / "private-industries"
    shutil.copytree(INDUSTRIES / "construction", private / "construction", ignore=shutil.ignore_patterns("businesses", "__pycache__"))
    target = private / "construction/businesses/master-of-the-fixes"
    target.mkdir(parents=True)
    demo = json.loads((INDUSTRIES / "construction/businesses/demo-home-repairs/profile.json").read_text("utf-8"))
    demo["profile"]["name"] = "Filled In Co"
    (target / "profile.json").write_text(json.dumps(demo), "utf-8")
    seed = read_seed_file("construction", "master-of-the-fixes", private)
    assert seed.profile.name == "Filled In Co"
    # Without the industry file the rule data cannot be checked, and the seed says so instead of loading it.
    (private / "construction/industry.py").unlink()
    from agentbu.style.loader import clear_industry_cache

    clear_industry_cache()
    with pytest.raises(SeedError):
        read_seed_file("construction", "master-of-the-fixes", private)


# ---------------------------------------------------------------------------------------------------------------------
# D5 and D6: Firebase Hosting (task 6).
# ---------------------------------------------------------------------------------------------------------------------
import fnmatch  # noqa: E402

check_static = load_deploy_module("check_static")
# The checks that belong to the other app, found by name (an app's backend names no other app, not even in an identifier).
OTHER_REQUIRED = getattr(check_static, f"{OTHER_APP.upper()}_REQUIRED")
OTHER_CHECK = getattr(check_static, f"check_{OTHER_APP}")
FIREBASE = json.loads((REPO / "firebase.json").read_text("utf-8"))
SITES_BY_ID = {entry["site"]: entry for entry in FIREBASE["hosting"]}
APP_NAMES = {p.name for p in (REPO / "apps").iterdir() if p.is_dir() and not p.name.startswith(".")}
OTHER_SITES = sorted(set(SITES_BY_ID) - {"contentbu"})  # the startup page and the other app


def test_d5_there_are_three_sites_with_the_ids_the_owner_chose_and_distinct_folders():
    # One site for the base's startup page and one per app folder (the app names are read from apps/, not written here:
    # an app's backend names no other app).
    assert set(SITES_BY_ID) == {"agentbu"} | APP_NAMES
    assert len({entry["public"] for entry in FIREBASE["hosting"]}) == len(SITES_BY_ID)
    for site, entry in SITES_BY_ID.items():
        assert entry["public"] == f"deploy/public/{site}"
    assert json.loads((REPO / ".firebaserc").read_text("utf-8"))["projects"]["default"] == "contentbu-73210"


def test_d5_the_contentbu_site_forwards_api_and_mcp_to_the_service_and_falls_back_to_the_app_last():
    rewrites = SITES_BY_ID["contentbu"]["rewrites"]
    run = {r["source"]: r["run"] for r in rewrites if "run" in r}
    assert run == {
        "/api/**": {"serviceId": "contentbu-api", "region": "us-west1"},
        "/mcp/**": {"serviceId": "contentbu-api", "region": "us-west1"},
    }
    sources = [r["source"] for r in rewrites]
    assert sources[-1] == "**" and rewrites[-1]["destination"] == "/index.html"
    assert not any(s.startswith("/private-capture") for s in sources)  # the standalone pages are redirected, not rewritten
    assert sources.index("/api/**") < sources.index("**") and sources.index("/mcp/**") < sources.index("**")


def test_d5_only_the_contentbu_and_other_app_sites_reach_the_backend_and_through_the_same_service():
    assert len(OTHER_SITES) == len(APP_NAMES)  # the startup page and every app but this one
    assert "rewrites" not in SITES_BY_ID["agentbu"]
    contentbu_api = next(r for r in SITES_BY_ID["contentbu"]["rewrites"] if r["source"] == "/api/**")
    rewrites = SITES_BY_ID[OTHER_APP]["rewrites"]
    # The page calls the API on its own origin (the base's CORS does not allow the App Check and judges' headers), through the one
    # backend process: the same service and region as ContentBu's /api/** rewrite (copied, not guessed).
    assert [r["source"] for r in rewrites] == ["/api/**", "/owner/**", "**"]
    assert rewrites[0] == contentbu_api
    assert {r["source"]: r["run"] for r in rewrites if "run" in r} == {"/api/**": contentbu_api["run"]}
    assert rewrites[1]["destination"] == "/owner/index.html" and rewrites[2]["destination"] == "/index.html"
    # Every other app that has a site: the same service and region for /api/**, and no other rule that runs a service.
    for app in sorted(APP_NAMES - {"contentbu"}):
        own = SITES_BY_ID[app]["rewrites"]
        assert own[0] == contentbu_api, app
        assert {r["source"] for r in own if "run" in r} == {"/api/**"}, app
        assert own[-1] == {"source": "**", "destination": "/index.html"}, app
def test_d5_every_site_puts_the_no_cache_rule_first_and_hashed_assets_immutable():
    for site, entry in SITES_BY_ID.items():
        first = entry["headers"][0]
        assert first["source"] == "**" and first["headers"] == [{"key": "Cache-Control", "value": "no-cache"}], site
    other = {h["source"]: h["headers"][0]["value"] for h in SITES_BY_ID[OTHER_APP]["headers"]}
    assert other["/index.html"] == "no-cache" and other["/owner/index.html"] == "no-cache"
    assert other["/assets/**"] == "public, max-age=31536000, immutable"
def test_d5_the_old_private_capture_pages_are_redirected_with_a_301_to_filterbu():
    redirects = SITES_BY_ID["contentbu"]["redirects"]
    assert {r["source"]: (r["type"], r["destination"]) for r in redirects} == {
        "/private-capture": (301, "https://filterbu.web.app"),
        "/private-capture/**": (301, "https://filterbu.web.app"),
    }
    # Nothing is left that would serve the old pages: no rewrite, and no header rule (the CSP block belonged to them).
    assert not any(str(r["source"]).startswith("/private-capture") for r in SITES_BY_ID["contentbu"]["headers"])
    assert not any("redirects" in entry for site, entry in SITES_BY_ID.items() if site != "contentbu")
    assert check_static.check_firebase_headers(FIREBASE) == []
    assert check_static.check_firebase_redirects(FIREBASE) == []
def test_d5_the_redirect_check_finds_a_missing_wrong_or_leftover_rule():
    def broken(change):
        config = json.loads(json.dumps(FIREBASE))
        change(next(e for e in config["hosting"] if e["site"] == "contentbu"))
        return check_static.check_firebase_redirects(config)
    assert any("no redirect for /private-capture/**" in p for p in broken(lambda e: e["redirects"].pop()))
    assert any("no redirect for /private-capture" in p for p in broken(lambda e: e.pop("redirects")))
    assert any("301" in p for p in broken(lambda e: e["redirects"][0].update(type=302)))
    assert any("https://filterbu.web.app" in p for p in broken(lambda e: e["redirects"][1].update(destination="https://example.com")))
    assert any("rewrite rule" in p for p in broken(lambda e: e["rewrites"].insert(0, {"source": "/private-capture/**", "destination": "/x"})))
    assert any("header rule" in p for p in broken(lambda e: e["headers"].append({"source": "/private-capture/**", "headers": []})))
def test_d5_the_header_check_finds_a_missing_rule_of_each_site():
    broken = json.loads(json.dumps(FIREBASE))
    contentbu = next(e for e in broken["hosting"] if e["site"] == "contentbu")
    contentbu["headers"] = [r for r in contentbu["headers"] if r["source"] != "/assets/**"]
    other = next(e for e in broken["hosting"] if e["site"] == OTHER_APP)
    other["headers"] = [r for r in other["headers"] if r["source"] != "/assets/**"]
    problems = check_static.check_firebase_headers(broken)
    assert any("[contentbu]" in p and "/assets/" in p for p in problems)
    assert any(f"[{OTHER_APP}]" in p and "/assets/" in p for p in problems)
def test_d5_every_site_refuses_to_serve_config_files_source_maps_and_dotfiles():
    for entry in FIREBASE["hosting"]:
        ignore = entry["ignore"]
        assert "**/*.map" in ignore and "**/firebase-config*.json" in ignore and "**/.*" in ignore
        for sample in ("firebase-config.local.json", "firebase-config.example.json"):
            assert any(fnmatch.fnmatch(sample, pattern.removeprefix("**/")) for pattern in ignore)


def test_d5_the_cache_rules_name_files_the_builds_really_produce():
    headers = {h["source"]: h["headers"][0]["value"] for h in SITES_BY_ID["contentbu"]["headers"]}
    for source in ("/index.html", "/sw.js", "/manifest.json"):
        assert headers[source] == "no-cache"
    assert "immutable" in headers["/assets/**"]
    web = REPO / "apps/contentbu/web"
    assert (web / "public/sw.js").is_file() and (web / "public/manifest.json").is_file()  # copied to the site root by Vite
    assert "/manifest.json" in (web / "index.html").read_text("utf-8")
    assert not any("webmanifest" in source for source in headers)


def test_d5_the_other_app_site_is_built_from_the_web_app_not_copied_from_the_placeholder():
    script = (DEPLOY / "build_static.sh").read_text("utf-8")
    assert f'cd "$ROOT/apps/{OTHER_APP}/web" && VITE_DEMO_BUSINESS_ID="$DEMO_ID" npm run build' in script
    assert f'cp -R "$ROOT/apps/{OTHER_APP}/web/dist/." "$OUT/{OTHER_APP}/"' in script
    assert f"deploy/sites/{OTHER_APP}" not in script.replace("# ", "#").split("set -euo")[1]  # no longer copied (the folder stays for a web test)
    assert f"apps/{OTHER_APP}/web/firebase-config.production.json" in script  # refuses to run without it, like private-capture's file
    ignored = (REPO / f"apps/{OTHER_APP}/web/.gitignore").read_text("utf-8").splitlines()
    assert "firebase-config.production.json" in ignored
    example = json.loads((REPO / f"apps/{OTHER_APP}/web/firebase-config.production.example.json").read_text("utf-8"))
    assert example["appCheck"]["provider"] == "recaptcha-enterprise"
    assert all(str(v).startswith("PLACEHOLDER") for v in [*example["firebase"].values(), example["appCheck"]["siteKey"]])
def _demo_id_block() -> str:
    script = (DEPLOY / "build_static.sh").read_text("utf-8")
    start = script.index('DEMO_ID="$(sed')
    return script[start:script.index("(cd ", start)]


def test_d5_the_other_app_build_gets_the_demo_id_from_the_public_ids_and_the_source_never_holds_it():
    block = _demo_id_block()
    assert "PUBLIC_BUSINESS_IDS" in block and "deploy/service.env.yaml" in block
    # The id is read at build time: it is in no source file of the page (the point of reading it from the deployment's public ids).
    demo_id = re.search(r'^PUBLIC_BUSINESS_IDS:\s*"([0-9a-f-]{36})', (DEPLOY / "service.env.yaml").read_text("utf-8"), re.M).group(1)
    web = REPO / f"apps/{OTHER_APP}/web"
    for path in [*web.glob("src/**/*.ts*"), *web.glob("*.html"), *web.glob("owner/*.html"), web / "vite.config.ts"]:
        assert demo_id not in path.read_text("utf-8"), path


def _bash():
    from pathlib import Path

    found = shutil.which("bash")
    git_bash = Path("C:/Program Files/Git/bin/bash.exe")
    # On Windows `bash` on PATH may be WSL's, which does not read Windows paths: prefer Git's.
    return str(git_bash) if git_bash.is_file() else found


@pytest.mark.skipif(_bash() is None, reason="no bash on this computer")
@pytest.mark.parametrize(
    "line, expected",
    [
        ('PUBLIC_BUSINESS_IDS: "a082d7db-af20-4f70-9c64-59213254d5bf"', "a082d7db-af20-4f70-9c64-59213254d5bf"),
        ('PUBLIC_BUSINESS_IDS: "a082d7db-af20-4f70-9c64-59213254d5bf,8c652a9f-6966-4960-8d07-a29226347064"', "a082d7db-af20-4f70-9c64-59213254d5bf"),
        ('PUBLIC_BUSINESS_IDS: ""', ""),
        ('PUBLIC_BUSINESS_IDS: "<placeholder>"', ""),
        ("OTHER: 1", ""),
    ],
)
def test_d5_the_demo_id_block_of_the_build_script_picks_the_first_id_or_nothing(tmp_path, line, expected):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/service.env.yaml").write_text(f"A: 1\n{line}\nB: 2\n", "utf-8")
    import subprocess

    script = f'ROOT="{tmp_path.as_posix()}"\n{_demo_id_block()}\nprintf "%s" "$DEMO_ID"'
    done = subprocess.run([_bash(), "-c", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout == expected, (done.stdout, done.stderr)


def test_d6_the_other_app_build_reads_the_production_file_and_refuses_to_run_without_it():
    plugin = (REPO / f"apps/{OTHER_APP}/web/build-config/publicConfig.ts").read_text("utf-8")
    assert 'apply: "build"' in plugin and "existsSync" in plugin and "throw new Error" in plugin  # dev and tests are untouched
    assert 'PRODUCTION_PROVIDER = "recaptcha-enterprise"' in plugin and "pickPublicConfig(JSON.parse" in plugin
    config = (REPO / f"apps/{OTHER_APP}/web/vite.config.ts").read_text("utf-8")
    assert 'productionAppCheckConfig(fileURLToPath(new URL("./firebase-config.production.json"' in config
def test_d5_the_build_script_makes_the_three_folders_and_runs_the_check():
    script = (DEPLOY / "build_static.sh").read_text("utf-8")
    for site in SITES_BY_ID:
        assert f"$OUT/{site}" in script
    assert 'VITE_BUSINESS_ID=""' in script  # a local .env must not reach the production bundle
    assert script.rstrip().endswith('check_static.py" "$OUT"')  # the last step
    # The standalone private-capture pages are no longer built or copied (the PWA still bundles the module from source, and its
    # production file is still required), and the PWA build is still there.
    commands = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    assert "private-capture && npm run build" not in commands and "$OUT/contentbu/private-capture" not in commands
    assert 'apps/contentbu/web" && VITE_BUSINESS_ID=""' in commands and 'cp -R "$ROOT/apps/contentbu/web/dist/." "$OUT/contentbu/"' in commands
    assert "apps/contentbu/private-capture/firebase-config.production.json" in commands
    for site in ("agentbu", OTHER_APP):  # the sites that keep a static folder in the repository
        assert (DEPLOY / "sites" / site / "index.html").is_file()


def _site(tmp_path, files: dict[str, str]):
    root = tmp_path / "contentbu"
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, "utf-8")
    return root


CLEAN = {
    "index.html": "<html></html>", "sw.js": "//", "manifest.json": "{}",
    "assets/app.js": 'const c={appCheck:{provider:"recaptcha-enterprise"}}',
}


def test_d6_a_clean_site_passes(tmp_path):
    assert check_static.check_site(_site(tmp_path, CLEAN), required=check_static.CONTENTBU_REQUIRED) == []


@pytest.mark.parametrize(
    "extra",
    [
        {"firebase-config.local.json": "{}"},
        {"assets/firebase-config.example.json": "{}"},
        {"assets/app.js.map": "{}"},
        {".env": "A=1"},
        {"assets/x.js": "t={fakes:1};location.search+'?fakes=a'"},
        # The fakes of the private-capture module (bundled in the PWA), and a script that points at a source map.
        {"assets/tx.js": 'const f=await import("./txFakes-a1.js")'},
        {"assets/tx.js": "x=fakeTransactionModel(p)"},
        {"assets/tx.js": "x=fakeTransactionSend(p)"},
        {"assets/tx.js": "x=fakeCloudSummary(p)"},
        {"assets/tx.js": "x=1;\n//# sourceMappingURL=tx.js.map\n"},
    ],
)
def test_d6_forbidden_files_and_test_code_are_found(tmp_path, extra):
    assert check_static.check_site(_site(tmp_path, {**CLEAN, **extra}), required=check_static.CONTENTBU_REQUIRED)


@settings(max_examples=60, deadline=None)
@given(
    quote=st.sampled_from(['"', "'", "`"]),
    key_quote=st.sampled_from(["", '"', "'", "`"]),
    gap=st.sampled_from(["", " ", "  "]),
    suffix=st.sampled_from([",siteKey:``}", "}", ", \"siteKey\": \"\"}"]),
)
def test_d6_the_debug_provider_is_found_in_any_quoting_a_minifier_or_json_produces(tmp_path_factory, quote, key_quote, gap, suffix):
    tmp_path = tmp_path_factory.mktemp("d6")
    text = f"x={{appCheck:{{{key_quote}provider{key_quote}{gap}:{gap}{quote}debug{quote}{suffix}}}"
    problems = check_static.check_site(_site(tmp_path, {**CLEAN, "assets/c.js": text}), required=check_static.CONTENTBU_REQUIRED)
    assert any("debug provider" in p for p in problems)


def test_d6_code_that_only_compares_with_debug_is_not_a_finding(tmp_path):
    code = 'if(provider!==`debug`)throw new Error("x");let a=cfg.appCheck?.provider||`debug`;'
    assert check_static.check_site(_site(tmp_path, {**CLEAN, "assets/c.js": code}), required=check_static.CONTENTBU_REQUIRED) == []


def test_d6_missing_required_files_are_named(tmp_path):
    problems = check_static.check_site(_site(tmp_path, {"index.html": "x"}), required=check_static.CONTENTBU_REQUIRED)
    assert {"contentbu: missing sw.js", "contentbu: missing manifest.json"} <= set(problems)
    assert not any("private-capture" in p for p in problems)  # the retired pages are no longer required


def test_d6_the_contentbu_site_must_carry_the_production_provider_in_the_pwa_bundle(tmp_path):
    enterprise = 'x={appCheck:{provider:`recaptcha-enterprise`,siteKey:`k`}}'
    assert check_static.check_site(_site(tmp_path, {**CLEAN, "assets/app.js": enterprise}), required=check_static.CONTENTBU_REQUIRED, production_provider=True) == []
    none = check_static.check_site(_site(tmp_path / "c", {**CLEAN, "assets/app.js": "x=1"}), required=check_static.CONTENTBU_REQUIRED, production_provider=True)
    assert any("the PWA has no recaptcha-enterprise" in p for p in none)


def test_d6_a_private_capture_folder_in_the_contentbu_site_is_refused(tmp_path):
    enterprise = 'x={appCheck:{provider:`recaptcha-enterprise`,siteKey:`k`}}'
    stale = {**CLEAN, "assets/app.js": enterprise, "private-capture/index.html": "<html></html>"}
    problems = check_static.check_site(_site(tmp_path, stale), required=check_static.CONTENTBU_REQUIRED, production_provider=True)
    assert any("private-capture/ must not be served" in p for p in problems)
    # Only the contentbu site is checked this way: another site may have a folder of that name.
    assert not any("private-capture/ must not" in p for p in check_static.check_site(_site(tmp_path / "b", stale), required=check_static.CONTENTBU_REQUIRED))


SUPPORT_CLEAN = {
    "index.html": '<script type="module" src="/assets/customer-a1.js"></script><link rel="modulepreload" href="/assets/shared-b2.js">',
    "owner/index.html": '<script type="module" src="/assets/owner-c3.js"></script><link rel="modulepreload" href="/assets/shared-b2.js">',
    "assets/customer-a1.js": 'import{a}from"./shared-b2.js";const e={VITE_RECAPTCHA_SITE_KEY:`site-key`};x="recaptcha-enterprise";import(`./firebase-d4.js`)',
    "assets/owner-c3.js": 'import{a}from"./shared-b2.js";console.log(a)',
    "assets/shared-b2.js": "export const a=1",
    "assets/firebase-d4.js": 'const u="https://firebaseappcheck.googleapis.com";class ReCaptchaEnterpriseProvider{}',
}
def _support(tmp_path, files):
    root = tmp_path / OTHER_APP
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, "utf-8")
    return root
def _support_problems(tmp_path, files):
    site = _support(tmp_path, files)
    return check_static.check_site(site, required=OTHER_REQUIRED) + OTHER_CHECK(site)
def test_d6_a_clean_other_app_site_passes(tmp_path):
    assert _support_problems(tmp_path, SUPPORT_CLEAN) == []
def test_d6_the_other_app_site_needs_the_owner_page_the_provider_and_the_site_key(tmp_path):
    no_owner = {k: v for k, v in SUPPORT_CLEAN.items() if k != "owner/index.html"}
    assert f"{OTHER_APP}: missing owner/index.html" in _support_problems(tmp_path / "a", no_owner)
    no_provider = {**SUPPORT_CLEAN, "assets/customer-a1.js": "const e={VITE_RECAPTCHA_SITE_KEY:`k`}"}
    assert any("no recaptcha-enterprise" in p for p in _support_problems(tmp_path / "b", no_provider))
    no_key = {**SUPPORT_CLEAN, "assets/customer-a1.js": 'x="recaptcha-enterprise";const e={VITE_RECAPTCHA_SITE_KEY:``}'}
    assert any("no reCAPTCHA site key" in p for p in _support_problems(tmp_path / "c", no_key))
def test_d6_the_other_app_owner_bundle_must_not_reach_the_firebase_sdk(tmp_path):
    by_import = {**SUPPORT_CLEAN, "assets/owner-c3.js": 'import{a}from"./shared-b2.js";import("./firebase-d4.js")'}
    assert any("firebase-d4.js" in p and "must not load the Firebase SDK" in p for p in _support_problems(tmp_path / "a", by_import))
    by_code = {**SUPPORT_CLEAN, "assets/shared-b2.js": 'export const a="https://firebaseappcheck.googleapis.com"'}
    assert any("shared-b2.js" in p and "Firebase SDK code" in p for p in _support_problems(tmp_path / "b", by_code))
def test_d6_the_other_app_site_gets_the_generic_checks_too(tmp_path):
    assert any("source map" in p for p in _support_problems(tmp_path / "a", {**SUPPORT_CLEAN, "assets/x.js.map": "{}"}))
    assert any("configuration file" in p for p in _support_problems(tmp_path / "b", {**SUPPORT_CLEAN, "firebase-config.production.json": "{}"}))
    assert any("debug provider" in p for p in _support_problems(tmp_path / "c", {**SUPPORT_CLEAN, "assets/y.js": 'x={provider:"debug"}'}))
def test_d6_check_public_runs_the_other_app_checks_on_the_other_app_folder(tmp_path):
    for name in ("contentbu", "agentbu", OTHER_APP):
        (tmp_path / name).mkdir()
        (tmp_path / name / "index.html").write_text("<html></html>", "utf-8")
    problems = check_static.check_public(tmp_path)
    assert f"{OTHER_APP}: missing owner/index.html" in problems
    assert any(p.startswith(f"{OTHER_APP}: the customer bundle has no") for p in problems)
def test_d6_the_production_build_reads_the_production_file_and_refuses_to_run_without_it():
    script = (DEPLOY / "build_static.sh").read_text("utf-8")
    assert "firebase-config.production.json" in script and "exit 1" in script
    # The PWA swaps the file name in its own build-only plugin.
    pwa = (REPO / "apps/contentbu/web/vite.config.ts").read_text("utf-8")
    assert 'apply: "build"' in pwa and "firebase-config.production.json" in pwa  # dev and tests keep the local file
    # The private-capture page does it through build/publicConfig.ts: a build-only plugin that loads the production file
    # (readFileSync, so a missing file stops the build), bundles only the public fields and refuses any other provider.
    page = (REPO / "apps/contentbu/private-capture/vite.page.config.ts").read_text("utf-8")
    assert 'publicFirebaseConfig("firebase-config.production.json")' in page
    assert "firebase-config.local.json" not in page.replace("`firebase-config.local.json`", "")  # the page config never names the local file in code
    plugin = (REPO / "apps/contentbu/private-capture/build/publicConfig.ts").read_text("utf-8")
    assert 'apply: "build"' in plugin and "readFileSync" in plugin  # dev and tests keep the local file; a missing file throws
    assert 'PRODUCTION_PROVIDER = "recaptcha-enterprise"' in plugin and "throw new Error" in plugin
    assert "pickPublicConfig(raw)" in plugin  # only the public fields are bundled


def test_the_production_firebase_file_is_git_ignored():
    ignored = (REPO / "apps/contentbu/private-capture/.gitignore").read_text("utf-8").splitlines()
    assert "firebase-config.production.json" in ignored and "firebase-config.local.json" in ignored


# ---------------------------------------------------------------------------------------------------------------------
# Task 8: the release script and the smoke check.
# ---------------------------------------------------------------------------------------------------------------------
import threading  # noqa: E402
from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: E402

smoke_check = load_deploy_module("smoke_check")
OTHER_HEALTH = getattr(smoke_check, f"run_{OTHER_APP}_checks")
RELEASE = (DEPLOY / "release.sh").read_text("utf-8")


def _release_commands() -> list[str]:
    """Every gcloud or firebase command of the script, continued lines joined."""
    joined = re.sub(r"\\\n\s*", " ", RELEASE)
    return [line.strip() for line in joined.splitlines() if re.search(r"(^|[\s(\"$])(gcloud|firebase) [a-z]", line) and not line.strip().startswith("#")]


def test_every_gcloud_and_firebase_command_names_the_project_explicitly():
    commands = _release_commands()
    assert len(commands) >= 8
    # `gcloud auth list` is the one command with no project (accounts are not per project).
    missing = [c for c in commands if "--project" not in c and "gcloud auth list" not in c and not c.startswith("echo")]
    assert missing == [], missing


def test_the_release_never_changes_the_default_project_or_reads_a_secret_value():
    assert "gcloud config set" not in RELEASE and "config set" not in RELEASE
    assert "versions access" not in RELEASE and "--data-file" not in RELEASE
    assert "gcloud config get-value" not in RELEASE  # nothing depends on the default project
    assert 'PROJECT="contentbu-73210"' in RELEASE


def test_the_release_checks_first_runs_migrations_before_the_revision_and_deploys_without_traffic():
    assert RELEASE.index("scan_secrets.py") < RELEASE.index("check_config.py") < RELEASE.index("gcloud builds submit")
    body = RELEASE[RELEASE.index("candidate)"):]
    assert body.index("migrate") < body.index("deploy") < body.index("verify")
    assert "--no-traffic --tag candidate" in RELEASE and "--wait" in RELEASE
    assert 'secrets versions describe' in RELEASE and "--set-secrets" in RELEASE
    assert ":${NEBIUS_SECRET_VERSION}" in RELEASE and not re.search(r"contentbu-[a-z-]+:latest", RELEASE)  # pinned versions, never "latest"
    assert "--max-instances 2" in RELEASE and "--min-instances 0" in RELEASE and "--cpu-boost" in RELEASE and "--memory 1Gi" in RELEASE


def test_the_migration_job_gets_only_the_database_secret_and_runs_alembic_from_the_image():
    job = next(c for c in _release_commands() if "run jobs deploy" in c)
    assert "DATABASE_URL=contentbu-database-url" in job and "NEBIUS" not in job
    assert "--args=-c,/srv/migrate/alembic.ini,upgrade,head" in job and "--max-retries 0" in job


class _Site(BaseHTTPRequestHandler):
    demos: list = []
    writes_refused = True
    home = "<html><link rel='manifest' href='/manifest.json'></html>"
    retired_status = 301  # what the retired pages answer; 200 stands for a page that is still served
    retired_location = "https://filterbu.web.app"
    seen: list = []

    def log_message(self, *args):  # silence
        pass

    def _send(self, status, body, ctype="text/html"):
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        type(self).seen.append(("GET", self.path))
        if self.path == "/":
            self._send(200, self.home)
        elif self.path == "/api/demo-businesses":
            self._send(200, json.dumps(self.demos), "application/json")
        elif self.path.endswith("/ideas"):
            self._send(200, "[]", "application/json")
        elif self.path in ("/private-capture", "/private-capture/", "/private-capture/transactions.html"):
            raw = b"moved"
            self.send_response(self.retired_status)
            if self.retired_status == 301:
                self.send_header("Location", self.retired_location)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        else:
            self._send(404, "no")

    def do_POST(self):
        type(self).seen.append(("POST", self.path))
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._send(401 if self.writes_refused else 201, "{}", "application/json")


def _serve(**attrs):
    handler = type("Handler", (_Site,), {"seen": [], **attrs})
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, handler, f"http://127.0.0.1:{server.server_port}"


def test_smoke_check_passes_on_a_good_site_and_only_reads_or_posts_without_a_token():
    server, handler, url = _serve(demos=[{"id": str(uuid4()), "name": "Demo"}])
    try:
        assert smoke_check.run_checks(url) == []
    finally:
        server.shutdown()
    assert {m for m, _ in handler.seen} == {"GET", "POST"}
    assert sum(1 for m, _ in handler.seen if m == "POST") == 1  # the one unauthenticated write probe


def test_smoke_check_names_each_failure():
    server, _, url = _serve(demos=[], writes_refused=False, retired_status=200)
    try:
        problems = smoke_check.run_checks(url)
        lenient = smoke_check.run_checks(url, allow_no_demo=True)
    finally:
        server.shutdown()
    assert any("no demo business" in p for p in problems) and not any("no demo business" in p for p in lenient)
    assert any("without a token -> 201" in p for p in problems)
    assert any("GET /private-capture/ -> 200" in p for p in problems)


def test_smoke_check_finds_a_retired_page_that_is_still_served_or_redirected_elsewhere():
    demos = [{"id": str(uuid4()), "name": "Demo"}]
    served, _, url = _serve(demos=demos, retired_status=200)  # the old page is back
    try:
        still_served = smoke_check.run_checks(url)
    finally:
        served.shutdown()
    assert [p for p in still_served if "/private-capture" in p] and all("expected a 301 to https://filterbu.web.app" in p for p in still_served if "/private-capture" in p)
    assert len([p for p in still_served if "/private-capture" in p]) == 3  # all three addresses are named
    wrong, _, url = _serve(demos=demos, retired_location="https://example.com")  # a 301 to some other place
    try:
        elsewhere = smoke_check.run_checks(url)
    finally:
        wrong.shutdown()
    assert len([p for p in elsewhere if "https://example.com" in p]) == 3


class _Hosting(BaseHTTPRequestHandler):
    """A stand-in for the two sites: pages with a hashed asset, headers, and the health answer."""
    health = json.dumps({"app": OTHER_APP, "ok": True})
    health_status = 200
    def log_message(self, *args):
        pass
    def _send(self, status, body="", headers=None, head=False):
        raw = body.encode()
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if not head:
            self.wfile.write(raw)
    def _answer(self, head):
        path = self.path
        no_cache = {"Cache-Control": "no-cache"}
        if path == "/":
            self._send(200, '<script src="/assets/customer-a1.js"></script>', no_cache, head)
        elif path == "/owner/":
            self._send(200, '<script src="/assets/owner-c3.js"></script>', no_cache, head)
        elif path in ("/index.html", "/owner/index.html"):
            self._send(200, "<html></html>", no_cache, head)
        elif path.startswith("/assets/"):
            self._send(200, "x", {"Cache-Control": "public, max-age=31536000, immutable"}, head)
        elif path == f"/api/{OTHER_APP}/health":
            self._send(self.health_status, self.health, {"Content-Type": "application/json"}, head)
        else:
            self._send(404, "no", {}, head)
    def do_GET(self):
        self._answer(False)
    def do_HEAD(self):
        self._answer(True)
def _hosting(**attrs):
    server = HTTPServer(("127.0.0.1", 0), type("H", (_Hosting,), attrs))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
def test_smoke_check_other_app_headers_assets_and_health_pass_on_a_good_site():
    server, url = _hosting()
    try:
        assert smoke_check.run_header_checks(OTHER_APP, url) == []
        assert OTHER_HEALTH(url) == []
    finally:
        server.shutdown()
    assert [path for path, _ in smoke_check.HEADER_CHECKS[OTHER_APP]] == ["/", "/index.html", "/owner/", "/owner/index.html"]
def test_smoke_check_names_a_wrong_health_answer():
    server, url = _hosting(health=json.dumps({"app": "contentbu", "ok": True}))
    try:
        health = OTHER_HEALTH(url)
    finally:
        server.shutdown()
    assert health and f"/api/{OTHER_APP}/health" in health[0]
    assert smoke_check.SECURITY_CHECKS == {} and all("/private-capture" not in p for p, _ in smoke_check.HEADER_CHECKS["contentbu"])
    down, url = _hosting(health_status=503, health="{}")
    try:
        assert OTHER_HEALTH(url)
    finally:
        down.shutdown()
def test_smoke_check_finds_a_dead_site():
    server, _, url = _serve()
    server.shutdown()
    server.server_close()
    with pytest.raises(OSError):
        smoke_check.run_checks(url)


def test_the_migration_template_says_to_state_backward_compatibility():
    template = (REPO / "agentbu/backend/alembic/script.py.mako").read_text("utf-8")
    assert "backward compatible" in template.lower()
