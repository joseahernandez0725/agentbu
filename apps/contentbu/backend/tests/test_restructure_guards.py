"""Guards of the restructure (AgentBu base and apps): nothing a user can see changed, and the names that stay, stay.

* The route table and every request/response shape (the OpenAPI ``paths``) and the two style packs (languages, rule
  data fields, required lines, hard and advisory rules, networks, checks, prompt hashes) equal the snapshot taken
  before the move (``data/baseline_snapshot.json``).
* The kept names: token format ``cbt_``, MCP server name, browser storage keys, token labels, tables, ports of the dev
  servers.
* The middleware order of the application.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from agentbu.auth.tokens import LABELS, TOKEN_RE
from agentbu.models import Base
from agentbu.plugin import ENTRY_POINT_GROUP, discover_plugins
from agentbu.style.capabilities import (
    pack_capture_inputs,
    pack_default_languages,
    pack_first_person_words,
    pack_hard_rules,
    pack_languages,
    pack_required_lines,
    pack_rule_data_fields,
    pack_trade_terms,
)
from contentbu.api.app import create_app
from contentbu.mcp_server.server import build_server
from contentbu.pack import load_style_pack
from repo_paths import REPO

BASELINE = json.loads((Path(__file__).parent / "data" / "baseline_snapshot.json").read_text(encoding="utf-8"))


def _openapi_paths():
    return create_app(None).openapi()["paths"]  # type: ignore[arg-type]


def test_the_route_table_is_the_one_before_the_move():
    # Routes added on purpose, reviewed: GET /api/contentbu/health (lean-base task 17, the shape every app has) and the base's own
    # POST /api/transactions (business-data task 8, minimal version).
    paths = _openapi_paths()
    routes = sorted([m, p] for p, v in paths.items() for m in v)
    assert routes == BASELINE["routes"]


def test_every_request_and_response_shape_is_the_one_before_the_move():
    digest = hashlib.sha256(json.dumps(_openapi_paths(), sort_keys=True).encode()).hexdigest()
    assert digest == BASELINE["openapi_paths_hash"]


def _pack_snapshot(slug: str) -> dict:
    p = load_style_pack(slug, use_cache=False)
    rd = {"license_line": "on", "license_number": "123456", "license_state": "CA"} if slug == "construction" else {}
    nets = {k: [n.max_length, n.display_name, n.open_url, n.text_param, list(n.post_domains)] for k, n in p.networks().items()}
    return {
        "languages": list(pack_languages(p)), "default": list(pack_default_languages(p)), "inputs": list(pack_capture_inputs(p)),
        "fields": [[f.name, f.description] for f in pack_rule_data_fields(p)],
        "required": list(pack_required_lines(p, rd)), "trade": sorted(pack_trade_terms(p)),
        "hard": list(pack_hard_rules(p, rd)), "hard_off": list(pack_hard_rules(p, {**rd, "license_line": "off"})),
        "fpw": {k: list(v) for k, v in pack_first_person_words(p).items()},
        "adv": [[a.slug, a.description, a.prompt_instruction] for a in p.advisory_rules],
        "checks": [c.slug for c in p.deterministic_checks], "nets": nets,
        "prompts": {n: hashlib.sha256(getattr(p, n + "_prompt").source.encode()).hexdigest() for n in ("generation", "idea", "classification", "review")},
    }


def test_the_construction_pack_is_the_one_before_the_move():
    assert _pack_snapshot("construction") == BASELINE["packs"]["construction"]


def test_the_professional_services_pack_is_the_one_before_the_move():
    assert _pack_snapshot("professional-services") == BASELINE["packs"]["professional-services"]


# -- the names that stay ----------------------------------------------------------------------------------


def test_the_token_format_keeps_its_prefix():
    assert TOKEN_RE.match("cbt_" + "a" * 32 + "_" + "b" * 64)
    assert not TOKEN_RE.match("abt_" + "a" * 32 + "_" + "b" * 64)


def test_the_token_labels_are_unchanged():
    assert LABELS == ("mcp", "extension", "pwa")


def test_the_mcp_server_is_still_called_contentbu():
    assert build_server().name == "ContentBu"


def test_the_tables_are_unchanged():
    assert sorted(Base.metadata.tables) == sorted(
        [
            "advisory_flags", "api_tokens", "business_profiles", "businesses", "capture_photos", "captures", "claims",
            "content_posts", "discarded_counters", "idea_captures", "ideas", "nebius_call_logs", "owner_edits", "rate_events",
            # Added on purpose by the base's revision 0008 (lean-base spec): the owner hand-off and the public-access limits.
            "owner_handoffs", "public_rate_events",
            # Added on purpose by the base's revision 0009 (business-data, task 8): the rows a business's owner chose to send.
            "transactions",
        ]
    )


def test_the_browser_storage_keys_are_unchanged():
    text = "\n".join(
        p.read_text(encoding="utf-8") for p in (REPO / "apps" / "contentbu" / "web" / "src").rglob("*") if p.suffix in {".ts", ".tsx"}
        and ".test." not in p.name
    )
    for key in ("contentbu.pwa", "contentbu.devices", "contentbu.language"):
        assert key in text, key


def test_the_dev_server_ports_are_unchanged():
    vite = (REPO / "apps" / "contentbu" / "web" / "vite.config.ts").read_text(encoding="utf-8")
    assert "port: 5174" in vite and "http://localhost:8001" in vite


# -- registration and middleware ---------------------------------------------------------------------------


def test_the_contentbu_plugin_is_found_through_the_entry_point_group():
    assert ENTRY_POINT_GROUP == "agentbu.apps"
    # Other apps may be installed in the same environment (the production image installs every app).
    assert "contentbu" in [p.name for p in discover_plugins()]


def test_the_middleware_order_is_the_one_before_the_move():
    from contentbu.limits import ContentBuLimits

    app = create_app(None, limits=ContentBuLimits(cors_allowed_origins=("https://x.example",)))  # type: ignore[arg-type]
    # Outermost first. Before the move, innermost to outermost: MCP gateway, CORS, upload limit, access log.
    assert [m.cls.__name__ for m in app.user_middleware] == ["AccessLog", "UploadLimit", "CORSMiddleware", "McpGateway"]


def test_the_application_title_is_agentbu():
    assert create_app(None).title == "AgentBu"  # type: ignore[arg-type]
