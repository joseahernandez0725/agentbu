"""Private capture stays copyable on its own: it is copied into a separate repository later.

The folder is copied to a temporary directory (its dependencies are linked, not downloaded), then type-checked and
tested there. A path or import that points outside the folder makes this fail. Skipped when ``npm`` is missing or the
dependencies are not installed.
"""
from __future__ import annotations

import shutil
import subprocess

import pytest
from repo_paths import REPO

SOURCE = REPO / "apps" / "contentbu" / "private-capture"


@pytest.mark.skipif(shutil.which("npx") is None, reason="npx not installed")
@pytest.mark.skipif(not (SOURCE / "node_modules").is_dir(), reason="private-capture dependencies not installed")
def test_the_folder_type_checks_and_passes_its_tests_when_copied_alone(tmp_path):
    copy = tmp_path / "private-capture"
    shutil.copytree(SOURCE, copy, ignore=shutil.ignore_patterns("node_modules", ".local", "dist", "firebase-config.local.json"))
    (copy / "node_modules").symlink_to(SOURCE / "node_modules", target_is_directory=True)
    for command in (["npx", "tsc", "-p", "tsconfig.json"], ["npx", "vitest", "--run"]):
        result = subprocess.run(command, cwd=copy, capture_output=True, text=True, timeout=600)
        assert result.returncode == 0, f"{' '.join(command)} failed in the copy:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}"
