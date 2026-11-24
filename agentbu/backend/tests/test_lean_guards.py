"""The base stays lean (lean-base spec, Requirement 11).

* In a base-only environment ``Base.metadata`` holds only the skeleton's tables. An app's model that comes back into the base fails here.
* No module of the base defines or imports a name that the lean-base move took out of the base, and the moved modules are gone.

These guards name the moved concepts on purpose: they are the list of what must not come back (like the industry words of K9).
"""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

from agentbu.models import Base

BACKEND = Path(__file__).resolve().parents[1]  # agentbu/backend
PACKAGE = BACKEND / "agentbu"

SKELETON_TABLES = frozenset(
    {
        "businesses",
        "business_profiles",
        "discarded_counters",
        "captures",
        "capture_photos",
        "nebius_call_logs",
        "api_tokens",
        "rate_events",
        # revision 0008
        "owner_handoffs",
        "public_rate_events",
        # revision 0009 (business-data, task 8, minimal version): the rows of a business that its owner chose to send
        "transactions",
    }
)

MOVED_MODULES = ("agentbu.captions", "agentbu.postcheck", "agentbu.claims")

# Every class, function and constant the move took to the app (docs/lean-base-inventory.md, section 3).
MOVED_NAMES = frozenset(
    {
        # models
        "Idea", "IdeaCapture", "ContentPost", "Claim", "AdvisoryFlag", "OwnerEdit",
        # modules' public names
        "compose_caption", "CAPTION_SEPARATOR", "run_post_checks", "CheckPack",
        "resolve_claims", "resolve_claims_detailed", "dropped_reason", "DroppedWithReason",
        "UNRESOLVED_SOURCE_REASON", "SEARCH_QUERY_REASON", "UNRESOLVED_SOURCE_CODE", "SEARCH_QUERY_CODE",
        # schemas
        "IdeaStatus", "PostStatus", "TITLE_MAX_LENGTH", "clip_title", "SourceLinkIn", "CaptureSubmitIn", "ExtensionCaptureIn",
        "AddSourcesIn", "IdeaOut", "CaptureSubmitOut", "FailedCheckOut", "ClaimSourceOut", "ClaimOut", "AdvisoryFlagOut",
        "ContentPostOut", "DroppedClaimOut", "GeneratedPostOut", "NetworkOut", "MeOut", "DemoBusinessOut", "AppSetupOut",
        "GeneratePostIn", "AttachResearchIn", "MarkPostedIn", "EditPostIn", "RawClaim", "RawPost", "OwnerEditMemory",
        "GenerationMemory",
        # repository
        "IdeaInput", "ClaimInput", "AdvisoryFlagInput", "PostInput", "PostComplianceUpdate", "StatusConflictError",
        "AlreadyAttachedError", "IDEA_STATUSES", "POST_STATUSES", "ContentRepository",
    }
)
MOVED_METHODS = frozenset(
    {
        "add_idea", "get_idea", "attach_capture_to_idea", "list_ideas", "update_idea_status", "list_rejected_ideas",
        "transition_idea_status", "save_post", "get_post", "list_posts", "apply_post_edit", "transition_post_status",
        "add_owner_edit", "list_owner_edits", "list_posts_citing_capture", "apply_capture_sources", "_get_idea", "_get_post",
        "_require_captures",
    }
)


def _python_files():
    skip = {".venv", "__pycache__", ".hypothesis", ".pytest_cache"}
    for path in sorted(BACKEND.rglob("*.py")):
        rel = path.relative_to(BACKEND)
        if skip & set(rel.parts) or "versions" in rel.parts or path == Path(__file__).resolve():
            continue
        yield rel, path


def test_the_base_metadata_holds_only_the_skeleton_tables():
    extra = sorted(set(Base.metadata.tables) - SKELETON_TABLES)
    assert not extra, f"tables of an app are declared in the base: {extra}"


def test_the_moved_modules_are_gone_from_the_base():
    assert [m for m in MOVED_MODULES if importlib.util.find_spec(m) is not None] == []


def test_no_base_module_defines_or_imports_a_moved_name():
    hits = []
    for rel, path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "agentbu":
                if node.module in MOVED_MODULES:
                    hits.append(f"{rel}:{node.lineno}: from {node.module}")
                hits += [f"{rel}:{node.lineno}: imports {a.name}" for a in node.names if a.name in MOVED_NAMES]
            elif isinstance(node, ast.Import):
                hits += [f"{rel}:{node.lineno}: import {a.name}" for a in node.names if a.name in MOVED_MODULES]
        if "tests" in rel.parts:
            continue  # a test may reuse a word (a local variable called ``idea``); only the package defines names
        for node in tree.body:
            names = []
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                names = [node.name]
                if isinstance(node, ast.ClassDef):
                    hits += [
                        f"{rel}:{m.lineno}: method {node.name}.{m.name}"
                        for m in node.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name in MOVED_METHODS
                    ]
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = [t.id for t in targets if isinstance(t, ast.Name)]
            hits += [f"{rel}:{node.lineno}: defines {n}" for n in names if n in MOVED_NAMES]
    assert not hits, "moved names are back in the base:\n" + "\n".join(hits)


def test_the_model_helpers_are_public_and_the_old_private_names_are_gone():
    import agentbu.models as models

    assert all(callable(getattr(models, n)) for n in ("uuid_pk", "created_at", "updated_at", "business_fk", "jsonb_default"))
    assert not [n for n in ("_uuid_pk", "_created_at", "_updated_at", "_business_fk", "_jsonb_default") if hasattr(models, n)]


def test_the_scan_does_find_a_moved_name():
    tree = ast.parse("from agentbu.schemas import IdeaOut\nclass ContentPost: ...")
    found = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and any(a.name in MOVED_NAMES for a in n.names)]
    assert found and "ContentPost" in MOVED_NAMES and "add_idea" in MOVED_METHODS
