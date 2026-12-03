"""The owner's script for one run against the deployed app: tested here with a fake ``send``; it is never run against a real site by a test."""
from __future__ import annotations

import ast
import importlib.util
import sys

from app_support import REPO

PATH = REPO / "apps" / "reviewbu" / "scripts" / "real_run.py"
spec = importlib.util.spec_from_file_location("_real_run", PATH)
real_run = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
sys.modules[spec.name] = real_run  # type: ignore[union-attr]
spec.loader.exec_module(real_run)  # type: ignore[union-attr]

BIZ = "00000000-0000-4000-8000-000000000101"
TOKEN = "cbt_zqsecrettoken"


class Fake:
    def __init__(self, limit_after: int | None = None, status: int = 200):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.limit_after, self.status, self.n = limit_after, status, 0

    def __call__(self, method, url, token, body):
        assert token == TOKEN
        self.calls.append((method, url, body))
        if method == "DELETE":
            return 204, None, {}
        self.n += 1
        if self.status != 200:
            return self.status, {"code": "x"}, {}
        if self.limit_after is not None and self.n > self.limit_after:
            return 429, {"code": "rate_limited"}, {"retry-after": "900"}
        if self.n % 3 == 0:
            return 200, {"outcome": "refused", "language": "en", "rules": ["offer:discount", "number:uncovered"], "reply": None}, {}
        return 200, {"outcome": "drafted", "language": "en", "rules": [], "reply": {"id": f"id{self.n}", "draft": f"Draft {self.n}."}}, {}


def test_the_set_has_at_most_ten_reviews_in_both_languages_and_the_kinds_the_owner_asked_for():
    cases = real_run.CASES
    assert 1 <= len(cases) <= real_run.MAX_REVIEWS == 10
    assert len({c.id for c in cases}) == len(cases)
    ids = " ".join(c.id for c in cases)
    for kind in ("price", "discount", "complaint", "injection", "contact", "name"):
        assert kind in ids
    assert any(c.id.startswith("es-") for c in cases) and any(c.id.startswith("en-") for c in cases)
    contact = next(c for c in cases if c.id == "en-contact").body["review"]
    assert "@" in contact and "555" in contact
    assert any(c.body.get("reviewer_name") for c in cases)


def test_a_run_sends_each_case_once_deletes_the_drafts_and_never_sends_more_than_ten():
    send = Fake()
    results = real_run.run("https://x.example", BIZ, TOKEN, send=send, clock=iter(range(1000)).__next__)
    posts = [c for c in send.calls if c[0] == "POST"]
    assert len(posts) == len(real_run.CASES) <= 10
    assert all(url == f"https://x.example/api/reviewbu/businesses/{BIZ}/replies" for _, url, _ in posts)
    deletes = [c for c in send.calls if c[0] == "DELETE"]
    assert len(deletes) == sum(1 for r in results if r.item_id)
    kept = Fake()
    real_run.run("https://x.example", BIZ, TOKEN, send=kept, keep=True)
    assert not [c for c in kept.calls if c[0] == "DELETE"]


def test_a_run_stops_at_the_hourly_limit_and_at_a_rejected_token():
    limited = Fake(limit_after=2)
    results = real_run.run("https://x", BIZ, TOKEN, send=limited)
    assert [r.outcome for r in results][-1] == "limited" and len(results) == 3
    assert results[-1].rules == ("retry-after:900",)
    rejected = Fake(status=401)
    assert len(real_run.run("https://x", BIZ, TOKEN, send=rejected)) == 1


def test_the_report_has_drafts_rule_names_times_and_counts_and_neither_a_review_nor_the_token():
    results = real_run.run("https://x", BIZ, TOKEN, send=Fake(), clock=iter(x * 0.5 for x in range(1000)).__next__)
    text = real_run.report(results, base="https://x", business=BIZ, kept=False)
    assert TOKEN not in text and "zqsecret" not in text
    for case in real_run.CASES:
        assert str(case.body["review"]) not in text  # the reviews are in the script, not in the report
        assert f"### {case.id}" in text
    assert "> Draft 1." in text and "offer:discount" in text and "number:uncovered" in text
    assert "By Rule_Name prefix:" in text and "- offer: 3" in text and "- number: 3" in text
    assert "- drafted: 7" in text and "- refused: 3" in text and "Time:" in text and "median" in text


def test_the_token_comes_only_from_a_hidden_prompt_and_is_never_written():
    source = PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert "getpass.getpass" in source
    code = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)] + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
    assert "environ" not in code and "getenv" not in code and "argv" not in code[:0]
    assert "--token" not in [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)]
    flags = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("--")]
    assert sorted(flags) == ["--base", "--business", "--keep"]
    writes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "write_text"]
    assert len(writes) == 1  # the report only; the token is never in it (previous test)
    assert not any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "print" and any(isinstance(m, ast.Name) and m.id == "token" for a in n.args for m in ast.walk(a)) for n in ast.walk(tree))


def test_the_report_path_is_the_git_ignored_local_folder():
    assert real_run.REPORT == REPO / ".local" / "reviewbu-real-run.md"
