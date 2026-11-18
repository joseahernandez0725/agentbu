"""Verify an app built by the new-app hook (or any app under apps/).

    <base virtualenv python> .kiro/scripts/verify_app.py <name>

Run it with the base's interpreter (``agentbu/backend/.venv/Scripts/python`` on Windows, ``agentbu/backend/.venv/bin/python``
elsewhere): it imports ``agentbu.testing.app_shape`` and starts pytest with the same interpreter. It prints one line per
check and exits 1 when any failed:

1. the App_Shape of ``apps/<name>/`` (every file, the entry point, the public-imports rule, no other app named);
2. the app's own tests (``apps/<name>/backend/tests``);
3. the base's guards: ``test_agnostic_base.py`` and, when it exists, ``test_all_apps_shape.py``.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_BACKEND = ROOT / "agentbu" / "backend"


def _pytest(cwd: Path, *targets: str) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=600,
    )
    lines = [line for line in (proc.stdout + proc.stderr).strip().splitlines() if line.strip()]
    results = [line for line in lines if " passed" in line or " failed" in line or " error" in line]
    return proc.returncode == 0, results[-1] if results else (lines[-1] if lines else "no output")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: verify_app.py <name>")
        return 2
    name = argv[1]
    app_dir = ROOT / "apps" / name
    if not (app_dir / "backend").is_dir():
        print(f"FAIL  apps/{name}/backend does not exist")
        return 1

    from agentbu.testing.app_shape import check_app

    failed = False

    problems = check_app(app_dir)
    print(f"{'FAIL' if problems else 'PASS'}  shape of apps/{name}")
    for problem in problems:
        print(f"      - {problem}")
    failed |= bool(problems)

    ok, summary = _pytest(app_dir / "backend")
    print(f"{'PASS' if ok else 'FAIL'}  tests of apps/{name}/backend: {summary}")
    failed |= not ok

    guards = ["tests/test_agnostic_base.py"]
    if (BASE_BACKEND / "tests" / "test_all_apps_shape.py").is_file():
        guards.append("tests/test_all_apps_shape.py")
    ok, summary = _pytest(BASE_BACKEND, *guards)
    print(f"{'PASS' if ok else 'FAIL'}  base guards ({', '.join(Path(g).name for g in guards)}): {summary}")
    failed |= not ok

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
