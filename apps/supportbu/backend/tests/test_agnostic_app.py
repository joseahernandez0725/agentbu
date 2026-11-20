"""The app's code names no industry and no business (its own K9): SupportBu has one generic prompt, and an industry reaches it only
through a business's public facts. The words are read from the folders of ``agentbu/industries/`` (industry slugs, business folder
names and the profiles' names), so this test names none itself. Another app's name is checked by the base's shape checker."""
from __future__ import annotations

import json
import re

from app_support import REPO

PACKAGE = REPO / "apps" / "supportbu" / "backend" / "supportbu"
INDUSTRIES = REPO / "agentbu" / "industries"
SCANNED = {".py", ".md", ".json", ".toml", ".txt", ".j2"}


def _forbidden_words() -> set[str]:
    words: set[str] = set()
    for industry in (p for p in INDUSTRIES.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        words |= {industry.name, industry.name.replace("-", " ")}
        for business in (p for p in (industry / "businesses").glob("*") if p.is_dir()):
            words |= {business.name, business.name.replace("-", " ")}
            profile = business / "profile.json"
            if profile.is_file():
                name = json.loads(profile.read_text(encoding="utf-8")).get("profile", {}).get("name")
                if isinstance(name, str) and name.strip():
                    words.add(name)
    return {w.lower() for w in words if len(w) >= 4}


def test_the_word_list_is_read_from_real_folders():
    assert len(_forbidden_words()) >= 6


def test_k9_the_app_code_names_no_industry_and_no_business():
    patterns = [re.compile(r"(?<![a-z0-9-])" + re.escape(w) + r"(?![a-z0-9-])", re.IGNORECASE) for w in _forbidden_words()]
    hits = []
    files = [p for p in PACKAGE.rglob("*") if p.is_file() and p.suffix in SCANNED and "__pycache__" not in p.parts]
    assert len(files) >= 10
    for path in files:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(p.search(line) for p in patterns):
                hits.append(f"{path.relative_to(PACKAGE).as_posix()}:{n}: {line.strip()[:80]}")
    assert not hits, "industry or business words in the app code:\n" + "\n".join(hits)
