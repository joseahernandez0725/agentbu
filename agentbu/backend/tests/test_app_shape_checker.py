"""The new-app recipe: the script builds the shape, the checker accepts it and rejects what is wrong with it.

Everything happens in a temporary copy of the repository layout (never in the real ``apps/``): the throwaway app is made by the same
``new_app.py`` that the hook runs, checked by the same ``check_app`` that the all-apps test uses, tested with its own tests, and
then the temporary folder is removed with the test.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import agentbu
from agentbu.testing.app_shape import check_app, import_problems, naming_problems, other_app_names, package_name

ROOT = Path(__file__).resolve().parents[3]  # the repository
SCRIPT = ROOT / ".kiro" / "scripts" / "new_app.py"
NAME = "zz-throwaway"
APP_MD = """# Throwaway

A tiny app made only to prove that the new-app recipe works.

## Tools it uses

- the honesty checks
- the owner hand-off
"""


def _load_script():
    spec = importlib.util.spec_from_file_location("new_app_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["new_app_script"] = module
    spec.loader.exec_module(module)
    return module


new_app = _load_script()


@pytest.fixture
def repo(tmp_path):
    """A temporary repository layout with APP.md of the throwaway app and one other app folder."""
    (tmp_path / "apps" / NAME).mkdir(parents=True)
    (tmp_path / "apps" / NAME / "APP.md").write_text(APP_MD, encoding="utf-8")
    (tmp_path / "apps" / "other-app").mkdir()
    (tmp_path / "apps" / "other-app" / "README.md").write_text("another app\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def built(repo):
    written = new_app.build_app(repo, NAME, taken=set())
    return repo, written


def app_dir(repo: Path) -> Path:
    return repo / "apps" / NAME


def test_the_script_writes_exactly_the_shape(built):
    repo, written = built
    assert sorted(p.as_posix() for p in written) == sorted(
        [
            ".kiro/steering/zz-throwaway.md",
            "apps/zz-throwaway/README.md",
            "apps/zz-throwaway/backend/pyproject.toml",
            "apps/zz-throwaway/backend/zz_throwaway/__init__.py",
            "apps/zz-throwaway/backend/zz_throwaway/plugin.py",
            "apps/zz-throwaway/backend/zz_throwaway/api/__init__.py",
            "apps/zz-throwaway/backend/zz_throwaway/api/health.py",
            "apps/zz-throwaway/backend/zz_throwaway/migrations/versions/.gitkeep",
            "apps/zz-throwaway/backend/tests/test_app_shape.py",
        ]
    )
    assert (repo / "apps" / NAME / "APP.md").read_text(encoding="utf-8") == APP_MD  # the input stays


def test_the_description_and_the_tools_come_from_app_md_and_nothing_is_left_unfilled(built):
    repo, _ = built
    note = (repo / ".kiro" / "steering" / f"{NAME}.md").read_text(encoding="utf-8")
    readme = (app_dir(repo) / "README.md").read_text(encoding="utf-8")
    assert "A tiny app made only to prove" in note and "A tiny app made only to prove" in readme
    assert "- the honesty checks" in note and "- the owner hand-off" in note
    for path in [*app_dir(repo).rglob("*"), repo / ".kiro" / "steering" / f"{NAME}.md"]:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            for placeholder in ("__NAME__", "__PKG__", "__CLASS__", "__DESCRIPTION__", "__TOOLS__"):
                assert placeholder not in text, f"{placeholder} left in {path.name}"


def test_a_built_app_has_the_shape_and_names_no_other_app(built):
    repo, _ = built
    assert check_app(app_dir(repo)) == []
    assert other_app_names(app_dir(repo)) == ["other-app"]


def test_the_app_tests_that_the_script_writes_pass_on_their_own(built):
    repo, _ = built
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=app_dir(repo) / "backend",
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 passed" in result.stdout


def test_the_script_runs_as_a_command_and_stops_on_a_stop_condition(repo):
    ok = subprocess.run([sys.executable, str(SCRIPT), NAME, "--root", str(repo)], capture_output=True, text=True)
    # An installed plugin may share the name only by accident; the throwaway name is reserved for this test.
    assert ok.returncode == 0, ok.stdout + ok.stderr
    again = subprocess.run([sys.executable, str(SCRIPT), NAME, "--root", str(repo)], capture_output=True, text=True)
    assert again.returncode == 1 and "STOP" in again.stdout and "already exists" in again.stdout


@pytest.mark.parametrize("bad", ["Bad_Name", "-lead", "trail-", "UPPER", "a b", "a/b", "..", ""])
def test_a_name_that_is_not_lower_case_letters_digits_and_hyphens_is_refused(repo, bad):
    with pytest.raises(new_app.NewAppError):
        new_app.build_app(repo, bad, taken=set())


def test_an_existing_app_an_installed_plugin_and_an_empty_description_stop_the_recipe(repo):
    with pytest.raises(new_app.NewAppError, match="installed plugin"):
        new_app.build_app(repo, NAME, taken={NAME})
    (app_dir(repo) / "APP.md").write_text("  \n", encoding="utf-8")
    with pytest.raises(new_app.NewAppError, match="missing or empty"):
        new_app.build_app(repo, NAME, taken=set())
    assert not (app_dir(repo) / "backend").exists()  # a stop writes nothing
    (app_dir(repo) / "APP.md").write_text(APP_MD, encoding="utf-8")
    (app_dir(repo) / "backend").mkdir()
    with pytest.raises(new_app.NewAppError, match="already exists"):
        new_app.build_app(repo, NAME, taken=set())


def test_the_script_never_overwrites_a_file(repo):
    steering = repo / ".kiro" / "steering"
    steering.mkdir(parents=True)
    (steering / f"{NAME}.md").write_text("mine\n", encoding="utf-8")
    with pytest.raises(new_app.NewAppError, match="never overwrite"):
        new_app.build_app(repo, NAME, taken=set())
    assert (steering / f"{NAME}.md").read_text(encoding="utf-8") == "mine\n"
    assert not (app_dir(repo) / "backend").exists() and not (app_dir(repo) / "README.md").exists()  # nothing half built


# -- the checker rejects each thing that is wrong -----------------------------------------------------------------------


def _problems(repo: Path) -> list[str]:
    return check_app(app_dir(repo))


def test_a_missing_piece_is_reported_by_name(built):
    repo, _ = built
    (app_dir(repo) / "backend" / "zz_throwaway" / "api" / "health.py").unlink()
    (repo / ".kiro" / "steering" / f"{NAME}.md").unlink()
    problems = _problems(repo)
    assert any("api/health.py" in p for p in problems) and any(f".kiro/steering/{NAME}.md" in p for p in problems)


def test_a_wrong_entry_point_name_or_dependency_is_reported(built):
    repo, _ = built
    pyproject = app_dir(repo) / "backend" / "pyproject.toml"
    original = pyproject.read_text(encoding="utf-8")
    pyproject.write_text(original.replace('zz-throwaway = "zz_throwaway.plugin:plugin"', 'wrong = "zz_throwaway.plugin:plugin"'), encoding="utf-8")
    assert any("entry points" in p for p in _problems(repo))
    pyproject.write_text(original.replace('name = "zz-throwaway"', 'name = "other"'), encoding="utf-8")
    assert any("project name" in p for p in _problems(repo))
    pyproject.write_text(original.replace('    "agentbu",\n', ""), encoding="utf-8")
    assert any("does not depend on agentbu" in p for p in _problems(repo))


@pytest.mark.parametrize(
    "line, expected",
    [
        ("from agentbu.models import _uuid_pk", "private name"),
        ("from agentbu.seed import load_business", "not in agentbu.PUBLIC_MODULES"),
        ("import agentbu.logging_redaction as ok_but_not_this_one\nimport agentbu.secret_thing", "not in agentbu.PUBLIC_MODULES"),
    ],
)
def test_a_private_import_is_reported_from_the_syntax_tree(built, line, expected):
    repo, _ = built
    plugin = app_dir(repo) / "backend" / "zz_throwaway" / "plugin.py"
    plugin.write_text(plugin.read_text(encoding="utf-8") + f"\n{line}\n", encoding="utf-8")
    assert any(expected in p for p in _problems(repo))


def test_a_comment_or_a_string_that_looks_like_a_private_import_is_not_an_import(built):
    repo, _ = built
    plugin = app_dir(repo) / "backend" / "zz_throwaway" / "plugin.py"
    plugin.write_text(plugin.read_text(encoding="utf-8") + '\n# from agentbu.seed import x\nTEXT = "import agentbu.seed"\n', encoding="utf-8")
    assert _problems(repo) == []


def test_naming_another_app_is_reported_but_a_longer_word_is_not(built):
    repo, _ = built
    plugin = app_dir(repo) / "backend" / "zz_throwaway" / "plugin.py"
    original = plugin.read_text(encoding="utf-8")
    plugin.write_text(original + "\n# talks to other-app\n", encoding="utf-8")
    assert any("names another app (other-app)" in p for p in _problems(repo))
    plugin.write_text(original + "\n# another-apple is not it\n", encoding="utf-8")
    assert _problems(repo) == []


def test_the_public_list_is_a_plain_tuple_of_base_modules_with_no_duplicates_and_no_private_names():
    modules = agentbu.PUBLIC_MODULES
    assert isinstance(modules, tuple) and len(set(modules)) == len(modules)
    assert all(m == "agentbu" or m.startswith("agentbu.") for m in modules)
    assert not [m for m in modules if any(part.startswith("_") for part in m.split("."))]
    assert package_name("zz-throwaway") == "zz_throwaway"
    assert import_problems(Path(__file__).parent / "nonexistent", modules) == []
    assert naming_problems(Path(__file__).parent / "nonexistent", ["x"]) == []
