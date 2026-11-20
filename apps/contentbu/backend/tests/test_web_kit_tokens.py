"""The base's web kit (``agentbu/web-kit/``) is the single source of the skeleton theme: this app's stylesheet keeps the same token
values, and its logo is a byte copy of the kit's.

A Python test reading both files from disk, so the PWA's build configuration does not have to allow the kit's folder.
"""
from __future__ import annotations

import re

from repo_paths import REPO

KIT = REPO / "agentbu" / "web-kit"
PWA = REPO / "apps" / "contentbu" / "web"


def _root_tokens(css: str) -> dict[str, str]:
    block = re.search(r":root\s*\{([^}]*)\}", css)
    assert block, "no :root block"
    return {m[1]: m[2].strip() for m in re.finditer(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block[1], re.IGNORECASE)}


def test_the_pwa_stylesheet_holds_every_kit_token_with_the_same_value():
    kit = _root_tokens((KIT / "tokens.css").read_text(encoding="utf-8"))
    pwa = _root_tokens((PWA / "src" / "styles.css").read_text(encoding="utf-8"))
    assert len(kit) >= 15
    assert {name: pwa.get(name) for name in kit} == kit


def test_the_pwa_logo_is_a_byte_copy_of_the_kit_logo():
    assert (PWA / "public" / "icons" / "logo.svg").read_bytes() == (KIT / "logo.svg").read_bytes()


def test_the_kit_holds_only_its_two_files_and_a_readme():
    assert sorted(p.name for p in KIT.iterdir() if p.is_file()) == ["README.md", "logo.svg", "tokens.css"]
