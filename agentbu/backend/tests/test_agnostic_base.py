"""The base is a base: it imports no app, names no app and names no industry.

* Property K9 (the base names no industry): no industry identifier, path, network or trade word in the base's code.
  The industry data under ``agentbu/industries/`` is excluded, because it names its industry by design.
* No file under ``agentbu/`` names an app. The one allowed word is the legacy environment variable name, which the
  loader must spell to keep reading it.
* No Python file under ``agentbu/`` imports an app (read from the syntax tree, so a comment does not count and a
  string passed to ``import_module`` does).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]  # the agentbu/ folder
SKIP_DIRS = {"node_modules", ".venv", ".hypothesis", "__pycache__", "dist", ".pytest_cache", ".local", ".mypy_cache"}
SCANNED = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".html", ".css", ".ini", ".toml", ".mako", ".example"}
THIS_FILE = Path(__file__).resolve()
APP_NAMES = ("contentbu", "supportbu")
ALLOWED_APP_WORDS = ("CONTENTBU_APPS_DIR",)  # the legacy variable name, read for now (see agentbu.style.loader)

# The plain English word "construction" is allowed ("bound at construction"); the industry's name as an
# identifier, a path or a spec reference is not.
FORBIDDEN_INDUSTRY = re.compile(
    r"""["']construction["']|apps/construction|construction (?:spec|app|industry|pack)|"""
    r"""\bCSLB\b|\bInstagram\b|\bFacebook\b|\bcontractor\b|Master of the Fixes""",
    re.IGNORECASE,
)


def _files(*, include_industries: bool, include_tests: bool, suffixes=SCANNED):
    for path in BASE.rglob("*"):
        if not path.is_file() or (path.suffix not in suffixes and not (path.name == ".env.example" and ".example" in suffixes)):
            continue
        rel = path.relative_to(BASE)
        if SKIP_DIRS & set(rel.parts) or any(part.endswith(".egg-info") for part in rel.parts):
            continue
        if not include_industries and rel.parts[0] == "industries":
            continue
        if not include_tests and "tests" in rel.parts:
            continue
        if path.resolve() == THIS_FILE or path.name == "package-lock.json":
            continue
        yield rel, path


def _lines(path: Path):
    return enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1)


def test_k9_the_base_names_no_industry():
    hits = [
        f"{rel}:{n}: {line.strip()[:80]}"
        for rel, path in _files(include_industries=False, include_tests=False)
        for n, line in _lines(path)
        if FORBIDDEN_INDUSTRY.search(line)
    ]
    assert not hits, "industry words in the base:\n" + "\n".join(hits)


def test_k9_the_scan_does_find_a_forbidden_word():
    assert FORBIDDEN_INDUSTRY.search('pack = "construction"') and FORBIDDEN_INDUSTRY.search("a Contractor")
    assert not FORBIDDEN_INDUSTRY.search("bound at construction")


def test_k9_the_scan_covers_real_files():
    names = {rel.name for rel, _ in _files(include_industries=False, include_tests=False)}
    assert {"schemas.py", "number_coverage.py", "loader.py", "pyproject.toml"} <= names


def test_the_base_names_no_app():
    hits = []
    for rel, path in _files(include_industries=True, include_tests=True):
        for n, line in _lines(path):
            text = line
            for allowed in ALLOWED_APP_WORDS:
                text = text.replace(allowed, "")
            if any(name in text.lower() for name in APP_NAMES):
                hits.append(f"{rel}:{n}: {line.strip()[:80]}")
    assert not hits, "app names in the base:\n" + "\n".join(hits)


def test_the_name_scan_does_find_an_app_name():
    assert any(name in "Hello ContentBu".lower() for name in APP_NAMES)
    assert any(name in "support-SupportBu".lower() for name in APP_NAMES)


def _imported_names(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in {"import_module", "__import__"} and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str):
                    yield node.args[0].value


def _is_app(module: str) -> bool:
    root = module.split(".")[0]
    return root in APP_NAMES or root == "apps" or module.startswith("apps.")


def test_the_base_imports_no_app():
    hits = []
    python_files = list(_files(include_industries=True, include_tests=True, suffixes={".py"}))
    assert len(python_files) > 50
    for rel, path in python_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        hits += [f"{rel}: {name}" for name in _imported_names(tree) if _is_app(name)]
    assert not hits, "the base imports an app:\n" + "\n".join(hits)


def test_the_import_scan_does_find_an_app_import():
    tree = ast.parse("import contentbu.api\nfrom supportbu import x\nimportlib.import_module('contentbu.plugin')\nimport os")
    assert [n for n in _imported_names(tree) if _is_app(n)] == ["contentbu.api", "supportbu", "contentbu.plugin"]
