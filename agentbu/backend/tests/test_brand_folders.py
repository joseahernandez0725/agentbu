"""A real business's logo never goes in the repository (lean-base, Requirement 13.3), and the new-brand hook matches the right paths.

``.kiro/scripts/demo_businesses.json`` lists the invented demo businesses whose ``brand/`` folder may exist under
``agentbu/industries/<industry>/businesses/<business>/``. The brand script refuses any other business; this test fails when such a folder
is tracked by git (or, where git cannot be run, when it exists in the tree). Generic: it names no business.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repository
ALLOWLIST = ROOT / ".kiro" / "scripts" / "demo_businesses.json"
HOOK = ROOT / ".kiro" / "hooks" / "new-brand.json"
BRAND_FILE = re.compile(r"^agentbu/industries/[^/]+/businesses/([^/]+)/brand/.+$")


def demo_businesses() -> set[str]:
    return set(json.loads(ALLOWLIST.read_text(encoding="utf-8"))["businesses"])


def non_demo_brand_files(paths: list[str], demo: set[str]) -> list[str]:
    """The files of ``paths`` (relative, ``/`` separators) inside a ``brand/`` folder of a business that is not a demo."""
    return sorted(p for p in paths if (m := BRAND_FILE.match(p)) and m.group(1) not in demo)


def tracked_or_present_paths() -> list[str]:
    """Every file under the industries that git tracks, plus every file in the tree there (so a logo not yet added is caught too)."""
    paths = {p.relative_to(ROOT).as_posix() for p in (ROOT / "agentbu" / "industries").rglob("*") if p.is_file()}
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "--", "agentbu/industries"], capture_output=True, text=True, check=True, timeout=60
        ).stdout
        paths |= {line for line in out.splitlines() if line}
    except (OSError, subprocess.SubprocessError):
        pass  # no git here: the tree alone decides
    return sorted(paths)


def test_the_allowlist_is_a_list_of_folder_names():
    demo = demo_businesses()
    assert demo and all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) for name in demo)


def test_no_brand_folder_of_a_business_that_is_not_a_demo_is_tracked():
    assert non_demo_brand_files(tracked_or_present_paths(), demo_businesses()) == []


def test_every_demo_brand_folder_holds_a_logo_and_the_brand_made_from_it():
    for path in tracked_or_present_paths():
        match = BRAND_FILE.match(path)
        if match and path.endswith(("/logo.svg", "/logo.png")):
            folder = path.rsplit("/", 1)[0]
            assert (ROOT / folder / "brand.json").is_file(), f"{folder} has a logo and no brand.json (run the brand script)"


def test_the_checker_finds_a_real_business_s_logo():
    paths = [
        "agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg",
        "agentbu/industries/a-trade/businesses/a-shop/brand/brand.json",
        "agentbu/industries/a-trade/businesses/real-co/brand/logo.png",
        "agentbu/industries/a-trade/businesses/real-co/profile.json",
        "agentbu/industries/a-trade/businesses/real-co/brandy/x.png",
    ]
    assert non_demo_brand_files(paths, {"a-shop"}) == ["agentbu/industries/a-trade/businesses/real-co/brand/logo.png"]
    assert non_demo_brand_files(paths, {"a-shop", "real-co"}) == []


# -- the hook ------------------------------------------------------------------------------------------------------------


def _matcher() -> re.Pattern[str]:
    hook = json.loads(HOOK.read_text(encoding="utf-8"))["hooks"][0]
    assert hook["trigger"] == "PostFileCreate" and hook["action"]["type"] == "agent"
    return re.compile(hook["matcher"])


def test_the_hook_matches_a_logo_on_windows_and_linux_paths():
    matcher = _matcher()
    for path in (
        r"d:\work\repo\agentbu\industries\a-trade\businesses\a-shop\brand\logo.svg",
        r"agentbu\industries\a-trade\businesses\a-shop\brand\logo.png",
        "agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg",
        "/home/runner/work/repo/agentbu/industries/a-trade/businesses/a-shop/brand/logo.png",
    ):
        assert matcher.search(path), path


def test_the_hook_ignores_everything_else():
    matcher = _matcher()
    for path in (
        "agentbu/industries/a-trade/businesses/a-shop/brand/brand.json",
        "agentbu/industries/a-trade/businesses/a-shop/brand/logo.jpg",
        "agentbu/industries/a-trade/businesses/a-shop/brand/logo.svg.bak",
        "agentbu/industries/a-trade/businesses/a-shop/logo.svg",
        "agentbu/industries/a-trade/businesses/a-shop/brand/more/logo.svg",
        "apps/an-app/backend/.local/brand/logo.svg",
        "myagentbu/industries/a-trade/businesses/a-shop/brand/logo.svg",
    ):
        assert not matcher.search(path), path
