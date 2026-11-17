"""Property K9 for the app's code: ContentBu's backend module, PWA and private capture name no industry.

The industries' own folders (``apps/contentbu/industries``) are excluded: a pack names its industry by design. The scan
also runs in the base's suite over ``agentbu/`` (``test_agnostic_base.py``).
"""
from __future__ import annotations

import re

from repo_paths import REPO

APP = REPO / "apps" / "contentbu"
SCANNED_ROOTS = (APP / "backend" / "contentbu", APP / "web", APP / "private-capture")
SKIP_DIRS = {"node_modules", ".venv", ".hypothesis", "__pycache__", "dist", ".pytest_cache", ".local", "tests", "e2e", "scripts"}
SCANNED = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".html", ".css", ".ini", ".toml"}
FORBIDDEN = re.compile(
    r"""["']construction["']|apps/construction|construction (?:spec|app|industry|pack)|"""
    r"""\bCSLB\b|\bInstagram\b|\bFacebook\b|\bcontractor\b|Master of the Fixes""",
    re.IGNORECASE,
)


def _files():
    for root in SCANNED_ROOTS:
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in SCANNED:
                continue
            rel = path.relative_to(APP)
            if SKIP_DIRS & set(rel.parts) or path.name.endswith((".test.ts", ".test.tsx")) or path.name == "package-lock.json":
                continue
            if path.name == "firebase-config.local.json":
                continue
            yield rel, path


def test_k9_the_app_code_names_no_industry():
    hits = [
        f"{rel}:{n}: {line.strip()[:80]}"
        for rel, path in _files()
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1)
        if FORBIDDEN.search(line)
    ]
    assert not hits, "industry words in the app code:\n" + "\n".join(hits)


def test_k9_the_app_scan_covers_real_files():
    names = {rel.name for rel, _ in _files()}
    assert {"plugin.py", "pack.py", "App.tsx", "classify.ts"} <= names
