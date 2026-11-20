"""Task 3: the limits and the plugin, the strings, and the allowlist models (no database)."""
from __future__ import annotations

import re
import string

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from agentbu.api.app import create_app
from agentbu.limits import AppLimits
from agentbu.plugin import combine_limits
from agentbu.tools.guard import guard_answer
from agentbu.tools.prices import find_prices
from app_support import profile_object
from supportbu import schemas, strings
from supportbu.limits import SupportBuLimits
from supportbu.plugin import SupportbuPlugin

# -- limits and the plugin ----------------------------------------------------


def test_combining_with_the_base_keeps_the_base_values_and_adds_the_app_fields():
    base = AppLimits(public_per_ip_per_hour=7)
    combined = combine_limits(base, [("supportbu", SupportBuLimits(public_per_ip_per_hour=7))])
    assert isinstance(combined, AppLimits) and isinstance(combined, SupportBuLimits)
    assert combined.public_per_ip_per_hour == 7
    assert (combined.handoffs_per_ip_per_hour, combined.handoffs_per_business_per_hour, combined.max_customer_turns) == (3, 20, 8)


def test_the_app_starts_on_the_base_and_its_health_route_is_unchanged():
    app = create_app(None, plugins=[SupportbuPlugin()])  # type: ignore[arg-type]
    assert TestClient(app).get("/api/supportbu/health").json() == {"app": "supportbu", "ok": True}
    paths = set(app.openapi()["paths"])
    assert {
        "/api/public/businesses/{business_id}/supportbu",
        "/api/public/businesses/{business_id}/supportbu/conversation",
        "/api/supportbu/businesses/{business_id}/requests",
        "/api/supportbu/businesses/{business_id}/requests/{handoff_id}/seen",
    } <= paths


def test_every_public_route_sits_under_the_public_prefix_and_every_other_route_needs_the_owner():
    app = create_app(None, plugins=[SupportbuPlugin()])  # type: ignore[arg-type]
    for route in app.routes:
        path = getattr(route, "path", "")
        if "supportbu" not in path or path.endswith("/health"):
            continue
        assert path.startswith(("/api/public/businesses/{business_id}/", "/api/supportbu/businesses/{business_id}/")), path


# -- strings --------------------------------------------------------------------

_FIELDS = re.compile(r"\{([a-z_]+)\}")


def test_the_two_tables_have_the_same_keys_and_placeholders():
    en, es = strings.STRINGS["en"], strings.STRINGS["es"]
    assert en.keys() == es.keys()
    for key in en:
        assert set(_FIELDS.findall(en[key])) == set(_FIELDS.findall(es[key])), key
        assert en[key].strip() and es[key].strip()


def _filled(template: str) -> str:
    return template.format(**{name: "Sample" for _, name, _, _ in string.Formatter().parse(template) if name})


@pytest.mark.parametrize("language", ["en", "es"])
async def test_no_server_sentence_states_a_price(language):
    profile = profile_object()
    for key, template in strings.STRINGS[language].items():
        sentence = _filled(template)
        assert not find_prices(sentence), key
        assert not (await guard_answer(sentence, language=language, profile=profile, mode="demo")).refused, key


def test_the_contact_suffix_is_empty_without_a_contact():
    assert strings.contact_suffix("en", "") == ""
    assert strings.contact_suffix("es", "(555) 555-0101") == ": (555) 555-0101"
    assert strings.language_of("fr") == "en"


# -- models ---------------------------------------------------------------------

FORBIDDEN_NAMES = ("token", "secret", "password", "authorization", "hash", "key", "cookie")


def _names(model: type[BaseModel]) -> set[str]:
    found: set[str] = set()

    def walk(schema: dict, defs: dict) -> None:
        if "$ref" in schema:
            walk(defs[schema["$ref"].rsplit("/", 1)[-1]], defs)
            return
        for name, sub in schema.get("properties", {}).items():
            found.add(name)
            walk(sub, defs)
        for key in ("items", "anyOf", "allOf", "oneOf"):
            value = schema.get(key)
            for sub in value if isinstance(value, list) else [value] if isinstance(value, dict) else []:
                walk(sub, defs)

    schema = model.model_json_schema()
    walk(schema, schema.get("$defs", {}))
    return found


@pytest.mark.parametrize("model", [schemas.ConversationIn, schemas.ConversationOut, schemas.PublicBusinessOut, schemas.OwnerRequestOut])
def test_no_model_has_a_secret_looking_field(model):
    bad = [n for n in _names(model) if any(word in n.lower() for word in FORBIDDEN_NAMES)]
    assert not bad, bad


def test_a_turn_with_any_other_role_or_an_extra_field_is_refused():
    with pytest.raises(ValidationError):
        schemas.ConversationIn(turns=[{"role": "system", "text": "hi"}])
    with pytest.raises(ValidationError):
        schemas.ConversationIn(turns=[{"role": "customer", "text": "hi", "price": 5}])
    with pytest.raises(ValidationError):
        schemas.ConversationIn(language="fr")


def test_the_bounds_hold():
    ok = schemas.ConversationIn(turns=[{"role": "customer", "text": "x" * 500}, {"role": "assistant", "text": "y" * 800}])
    assert len(ok.turns) == 2
    for bad in (
        [{"role": "customer", "text": "x" * 501}],
        [{"role": "assistant", "text": "y" * 801}],
        [{"role": "customer", "text": "x"}] * 9,
        [{"role": "assistant", "text": "y" * 800}] * 8,  # 6,400 characters in all
    ):
        with pytest.raises(ValidationError):
            schemas.ConversationIn(turns=bad)
    with pytest.raises(ValidationError):
        schemas.ConversationIn(choices=["Not An Id"])
    with pytest.raises(ValidationError):
        schemas.ConversationIn(choices=["quote"] * 9)



