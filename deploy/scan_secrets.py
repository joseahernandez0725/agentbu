"""Scan a folder for secret-shaped strings before a build or a commit (deployment spec, requirements 3.4 and 3.5).

Finds:

* ``cbt_`` tokens (``cbt_<32 hex>_<64 hex>``);
* database URLs that carry a password of 8 or more characters (a placeholder such as ``USER:PASSWORD@`` or ``<password>`` is fine);
* private key blocks, Google API keys (``AIza...``) and JWT-like strings;
* a long value assigned to a name that says it is a secret (``api_key = "..."``);
* a ``.env`` file (``.env.example`` is allowed and is not read).

A finding names the file, the line and the kind. It **never prints the matched text**.

In a git checkout the scan covers the files git would add (tracked and untracked, minus ``.gitignore``), so local files such
as ``.env`` and ``*.local.json`` that git ignores are not read. Elsewhere it walks the folder and skips tool folders.

Usage: ``apps/contentbu/backend/.venv/bin/python deploy/scan_secrets.py [folder]`` (default: the repository). Exit 0 clean, 1 findings.
"""
from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".pytest_cache", ".hypothesis", ".local", ".firebase"}
SKIP_FILES = {"package-lock.json", "uv.lock", "poetry.lock"}
MAX_BYTES = 2_000_000

# A password that is only a placeholder: PASSWORD, <password>, ${PASSWORD}, $PASSWORD, ***, xxxx.
_PLACEHOLDER_PASSWORD = r"(?:<[^>@\s]*>|\$\{?[A-Za-z_]\w*\}?|\{[^}@\s]*\}|[A-Z][A-Z_]*|\*+|[xX]{3,})"
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("cbt-token", re.compile(r"cbt_[0-9a-f]{32}_[0-9a-f]{64}")),
    (
        "database-url-with-password",
        # A password shorter than 8 characters (the "u:p@h" of the tests) is not a generated one.
        re.compile(rf"postgres(?:ql)?(?:\+\w+)?://[^\s:/@'\"]+:(?!{_PLACEHOLDER_PASSWORD}@)[^\s@'\"/]{{8,}}@"),
    ),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    (
        "long-secret-assignment",
        re.compile(r"""(?i)(?:api[_-]?key|secret|token|password|passwd)["']?\s*[:=]\s*["'][A-Za-z0-9_\-+/=.]{32,}["']"""),
    ),
]


@dataclass(frozen=True)
class Finding:
    path: str
    line: int  # 0 for a finding about the file itself
    kind: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: {self.kind}"


def _is_env_file(name: str) -> bool:
    return (name == ".env" or name.startswith(".env.")) and name != ".env.example"


def _git_files(root: Path) -> list[Path] | None:
    """Files git would add under ``root``, or None when ``root`` is not a git checkout."""
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [root / p for p in out.decode("utf-8", "replace").split("\0") if p and (root / p).is_file()]


def _walk(root: Path) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]) or not path.is_file():
            continue
        yield path


def iter_files(root: Path) -> list[Path]:
    return _git_files(root) or list(_walk(root))


def scan(root: Path) -> list[Finding]:
    root = Path(root)
    findings: list[Finding] = []
    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        if _is_env_file(path.name):
            findings.append(Finding(rel, 0, "env-file"))
            continue
        if path.name == ".env.example" or path.name in SKIP_FILES:
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # binary or unreadable: not text a person pastes a key into
        for number, line in enumerate(text.splitlines(), start=1):
            for kind, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append(Finding(rel, number, kind))
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else REPO
    findings = scan(root)
    for finding in findings:
        print(f"scan_secrets: {finding}", file=sys.stderr)
    if findings:
        print(f"scan_secrets: {len(findings)} finding(s); values are never printed", file=sys.stderr)
        return 1
    print(f"scan_secrets: clean ({root})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
