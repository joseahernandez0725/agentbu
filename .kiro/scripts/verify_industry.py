"""Verify a newly built industry (both halves) without touching the base or the app code.

Usage (from ``apps/contentbu/backend``, with its virtualenv)::

    .venv/bin/python ../../../.kiro/scripts/verify_industry.py <slug>

The two halves of an industry: ``agentbu/industries/<slug>/`` (``industry.py``, ``businesses/``, README, ``INDUSTRY.md``)
and ``apps/contentbu/industries/<slug>/`` (``pack.py``, ``prompts/``, README).

For NEW industries only (built from an ``INDUSTRY.md``). On ``construction`` and ``professional-services`` it reports
leftovers by design: they have no ``INDUSTRY.md``, hold real business data instead of TODO markers, and legitimately use
the wording the leftover scan looks for. Those failures are expected, not bugs.

Exit code 0 when every check passes, 1 otherwise. The checks mirror what the pack tests of the existing industries
assert, for any slug: the real loaders load the industry and the pack, the four prompts render with the variables the
app passes, a missing variable raises, the declared checks resolve, a text over the limit fails ``length_limit``, the
example profile is refused while it holds TODO markers and is valid once they are filled, and no wording from another
industry was left behind. See ``.kiro/steering/new-industry.md``.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from jinja2 import UndefinedError

from agentbu.profile_rules import find_todo_markers
from agentbu.seed import SeedError, read_seed_file
from contentbu.postcheck import run_post_checks
from agentbu.style import AdvisoryRule
from contentbu.pack import StylePack, load_style_pack
from agentbu.style.capabilities import pack_languages, pack_required_lines, pack_rule_data_fields

REPO = Path(__file__).resolve().parents[2]
INDUSTRIES = REPO / "agentbu" / "industries"  # the base's half: industry.py, businesses/, README.md, INDUSTRY.md
PACKS = REPO / "apps" / "contentbu" / "industries"  # ContentBu's half: pack.py, prompts/, README.md
SUPPORTED_LANGUAGES = {"en", "es"}
# Wording of the two existing industries. It may appear in a new app only when its INDUSTRY.md uses it.
LEFTOVERS = (
    "tax", "bookkeep", "IRS", "ContaBu", "CSLB", "contractor", "homeowner", "license", "Master of the Fixes",
)

failures: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("ok   " if ok else "FAIL ") + message)
    if not ok:
        failures.append(message)


_RULE = AdvisoryRule(slug="r", description="d", prompt_instruction="i")
_CAPTURE = {
    "id": "cap-1", "content": "text", "source_url": "https://example.com", "source_title": "Page",
    "origin_app": "Claude", "captured_at": "2026-11-10", "verified": True, "kind": "research", "own": False,
    "media_type": "", "owner_note": "", "photo_description": "",
}


def prompt_variables(pack: StylePack) -> dict[str, dict]:
    languages = list(pack_languages(pack))
    return {
        "generation_prompt": {
            "business_name": "B", "description": "d", "audience": ["a"], "voice_samples": ["VOICE"],
            "owner_edits": [{"original": "ORIG", "edited": "EDITED", "language": languages[0]}],
            "rejected_ideas": ["REJECTED"], "idea_title": "T", "idea_summary": "S", "captures": [_CAPTURE],
            "today": "Sunday, November 8, 2026", "network_name": "N", "max_length": 1234,
            "hard_rules": ["HARD-RULE"], "languages": languages, "required_lines": [], "business_facts": {},
            "owner_language": "en",
        },
        "idea_prompt": {
            "business_name": "B", "topics": ["t"], "audience": ["a"], "captures": [_CAPTURE],
            "rejected_ideas": ["REJECTED"], "today": "Sunday, November 8, 2026", "kind": "research",
            "avoid_numbers": [], "owner_language": "en",
        },
        "classification_prompt": {"topics": ["t"], "audience": ["a"], "content": "some content"},
        "review_prompt": {"post_text": "A post", "advisory_rules": [_RULE], "owner_language": "en"},
    }


def verify_pack(slug: str) -> StylePack | None:
    try:
        pack = load_style_pack(slug, PACKS, industries_dir=INDUSTRIES, use_cache=False)
    except Exception as exc:  # the loader's message names the problem
        check(False, f"the loader loads the pack: {exc}")
        return None
    check(isinstance(pack, StylePack) and pack.slug == slug, "the loader loads the pack and its slug is the folder name")
    languages = pack_languages(pack)
    check(bool(languages) and set(languages) <= SUPPORTED_LANGUAGES, f"languages {languages} are en/es only")
    networks = pack.networks()
    check(bool(networks), f"networks declared: {sorted(networks)}")
    check(all(n.max_length > 0 and n.display_name for n in networks.values()), "every network has a limit and a name")
    checks = pack.deterministic_checks
    slugs = [c.slug for c in checks]
    check({"length_limit", "number_coverage"} <= set(slugs), f"checks resolve through the registry: {slugs}")
    check(bool(pack.hard_rules), "hard rules declared")
    check(bool(pack.advisory_rules) and all(r.slug and r.prompt_instruction for r in pack.advisory_rules),
          f"advisory rules: {[r.slug for r in pack.advisory_rules]}")
    for name, variables in prompt_variables(pack).items():
        out = getattr(pack, name).render(**variables)
        check(bool(out.strip()) and "{{" not in out, f"{name} renders")
        missing_ok = True
        for var in variables:
            partial = {k: v for k, v in variables.items() if k != var}
            try:
                getattr(pack, name).render(**partial)
            except UndefinedError:
                continue
            # Optional variables (documented as optional in the header) may be absent; the app always passes them.
            if var not in ("owner_language", "business_facts"):
                missing_ok = False
                print(f"     {name}: variable {var!r} is not required by the template")
        check(missing_ok, f"{name} requires the variables the app passes")
    generation = pack.generation_prompt.render(**prompt_variables(pack)["generation_prompt"])
    for marker in ("VOICE", "ORIG", "EDITED", "REJECTED", "HARD-RULE", "cap-1", "1234", "source_capture_id", '"texts"'):
        check(marker in generation, f"generation prompt carries {marker!r}")
    check("bullet points" in generation and "Do not add any number" in generation,
          "generation prompt keeps the format and number rules")
    classification = pack.classification_prompt.render(**prompt_variables(pack)["classification_prompt"])
    check("business_relevant" in classification and "personal" in classification, "classification prompt has both labels")
    review = pack.review_prompt.render(**prompt_variables(pack)["review_prompt"])
    check("flags" in review and "r:" in review, "review prompt lists the rules")

    # Over-limit text fails length_limit; a short text without numbers passes every deterministic check.
    network = next(iter(networks.values()))
    rule_data = {f.name: "x" for f in pack_rule_data_fields(pack)}
    try:
        lines = pack_required_lines(pack, rule_data)
    except Exception:
        lines = ()
    lang = languages[0]
    tail = "\n" + "\n".join(lines) if lines else ""
    over = run_post_checks(pack, rule_data, {lang: "x" * (network.max_length + 1) + tail}, [], network)
    check(not over.compliant, "a text over the network limit is not compliant")
    short = run_post_checks(pack, rule_data, {lang: "A short post." + tail}, [], network)
    check(short.compliant, "a short post with no numbers is compliant")
    return pack


def verify_files(slug: str) -> None:
    root = INDUSTRIES / slug
    pack_root = PACKS / slug
    for rel in ("INDUSTRY.md", "README.md", "industry.py"):
        check((root / rel).is_file(), f"agentbu/industries/{slug}/{rel} exists")
    for rel in ("README.md", "pack.py", "prompts/classification.j2", "prompts/idea.j2", "prompts/generation.j2",
                "prompts/review.j2"):
        check((pack_root / rel).is_file(), f"apps/contentbu/industries/{slug}/{rel} exists")
    readme = (root / "README.md").read_text(encoding="utf-8") if (root / "README.md").is_file() else ""
    check("## Open questions" in readme, "README.md has an 'Open questions' section")
    industry = (root / "INDUSTRY.md").read_text(encoding="utf-8").lower() if (root / "INDUSTRY.md").is_file() else ""
    scanned = [p for p in pack_root.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    scanned += [p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "INDUSTRY.md"]
    for word in LEFTOVERS:
        if word.lower() in industry:
            continue
        # Whole words only ("IRS" is not "first"). The README's open questions may name what the industry is silent on.
        pattern = re.compile(rf"\b{re.escape(word)}", re.IGNORECASE if len(word) > 3 else 0)
        hits = [
            str(p.relative_to(REPO))
            for p in scanned
            if p.is_file() and pattern.search(p.read_text(encoding="utf-8").split("## Open questions")[0])
        ]
        check(not hits, f"no leftover {word!r}" + (f" in {hits}" if hits else ""))
    for p in scanned:
        if p.suffix == ".py" or p.suffix == ".j2":
            check("TODO(owner)" not in p.read_text(encoding="utf-8"), f"no TODO(owner) in {p.relative_to(REPO)}")


def fill_todos(value):
    if isinstance(value, str):
        return "filled" if "TODO(owner)" in value else value
    if isinstance(value, dict):
        return {k: fill_todos(v) for k, v in value.items()}
    if isinstance(value, list):
        return [fill_todos(v) for v in value]
    return value


def verify_profiles(slug: str) -> None:
    businesses = sorted(p for p in (INDUSTRIES / slug / "businesses").glob("*/profile.json"))
    check(bool(businesses), "at least one example business profile.json")
    for path in businesses:
        name = path.parent.name
        raw = json.loads(path.read_text(encoding="utf-8"))
        check(raw.get("style_pack") == slug, f"{name}: style_pack is {slug!r}")
        todos = find_todo_markers(raw)
        check(bool(todos), f"{name}: holds TODO(owner) markers ({len(todos)})")
        try:
            read_seed_file(slug, name, INDUSTRIES)
            check(False, f"{name}: the seed refuses a profile with TODO markers")
        except SeedError as exc:
            check("TODO markers" in str(exc), f"{name}: the seed refuses it for its TODO markers")
        # Fill every marker in a temporary copy: the profile must then be valid for this pack.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_apps = Path(tmp)
            shutil.copytree(INDUSTRIES / slug, tmp_apps / slug, ignore=shutil.ignore_patterns("__pycache__"))
            target = tmp_apps / slug / "businesses" / name / "profile.json"
            target.write_text(json.dumps(fill_todos(copy.deepcopy(raw))), encoding="utf-8")
            try:
                seed = read_seed_file(slug, name, tmp_apps)
                check(True, f"{name}: valid once the TODO markers are filled ({seed.profile.owner_language})")
            except SeedError as exc:
                check(False, f"{name}: valid once the TODO markers are filled: {exc}")


USAGE = (
    "usage: verify_industry.py <slug>\n"
    "Verifies a NEW industry (both halves) built from agentbu/industries/<slug>/INDUSTRY.md. It is for new industries\n"
    "only: on the two existing ones (construction, professional-services) it reports leftovers by design."
)


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] in ("-h", "--help"):
        print(USAGE)
        return 0
    if len(argv) != 2 or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", argv[1]):
        print(USAGE, file=sys.stderr)
        return 2
    slug = argv[1]
    if not (INDUSTRIES / slug).is_dir():
        print(f"no such industry: {INDUSTRIES / slug}", file=sys.stderr)
        return 2
    verify_files(slug)
    verify_pack(slug)
    verify_profiles(slug)
    print()
    print(f"{len(failures)} failed" if failures else "all checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
