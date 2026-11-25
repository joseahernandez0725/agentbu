"""Public versus private facts: the projection is an allowlist, the context holds nothing private, a leak never leaves."""
from __future__ import annotations

import asyncio
import string
from types import SimpleNamespace

from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from agentbu.checks import get_check
from agentbu.models import BusinessProfile
from agentbu.style.types import CheckContext
from agentbu.tools.facts import (
    BOOKKEEPING_FIELDS,
    PRIVATE_CONTENT_FIELDS,
    PRIVATE_SETTING_FIELDS,
    PUBLIC_PROFILE_FIELDS,
    leaked_private_values,
    private_values,
    public_context,
    public_facts,
)
from agentbu.tools.guard import guard_answer
from agentbu.tools.normalize import normalize
from agentbu.tools.prices import FIXED_SENTENCES

# Every generated word starts with a prefix that no normal text contains. Without it a generated secret such as "audie" is
# found inside "audience" (a label or a field name in the context), and the test fails for a reason that is not a leak.
word = st.text(alphabet=string.ascii_letters, min_size=5, max_size=12).map(lambda w: "zqx" + w)
phrase = st.lists(word, min_size=1, max_size=3).map(" ".join)
phrases = st.lists(phrase, max_size=3)
LABELS = normalize("Business Phone Website Email Services Hours Areas served Negocio Telefono Sitio web Correo Servicios Horario Zonas de servicio")


@st.composite
def profiles(draw):
    return SimpleNamespace(
        name=draw(phrase),
        business_facts=draw(st.fixed_dictionaries({}, optional={"phone": phrase, "website": phrase, "email": phrase})),
        public_info=draw(st.fixed_dictionaries({}, optional={"services": phrases, "hours": phrases, "areas": phrases})),
        description=draw(st.none() | phrase),
        audience=draw(phrases),
        topics=draw(phrases),
        trusted_sources=draw(phrases),
        voice_samples=draw(phrases),
        hard_rules=draw(phrases),
        rule_data=draw(st.dictionaries(word, phrase, max_size=3)),
        timezone="America/Los_Angeles",
        owner_language="en",
        default_languages=[],
    )


def _independent(profile) -> bool:
    """No private text is a piece of a public string or of a label (those are public by the rule, tested apart)."""
    publics = [normalize(v) for v in public_facts(profile).values()] + [LABELS]
    return all(normalize(v) not in pub for values in private_values(profile).values() for v in values for pub in publics)


@given(profile=profiles(), language=st.sampled_from(["en", "es"]))
@settings(max_examples=200, deadline=None)
def test_the_public_context_holds_no_private_value(profile, language):
    assume(_independent(profile))
    context = public_context(profile, language)
    assert leaked_private_values(context, profile) == []
    for values in private_values(profile).values():
        for value in values:
            assert normalize(value) not in normalize(context)


@given(profile=profiles(), language=st.sampled_from(["en", "es"]), data=st.data())
@settings(max_examples=200, deadline=None)
def test_an_answer_that_contains_a_private_value_never_leaves_the_guard(profile, language, data):
    assume(_independent(profile))
    private = [(f, v) for f, values in private_values(profile).items() for v in values]
    assume(private)
    field_name, value = data.draw(st.sampled_from(private))
    answer = f"here is what you asked: {value}, thanks"
    assert leaked_private_values(answer, profile), f"the {field_name} text was not found in the answer"
    result = asyncio.run(guard_answer(answer, language=language, profile=profile, mode="demo"))
    assert result.refused and result.text == FIXED_SENTENCES[language]
    assert value not in result.text
    assert not any(value in reason for reason in result.reasons)


def _only(field_name: str, value: str) -> SimpleNamespace:
    """A profile whose only private text is ``value`` in ``field_name`` (for the pinned examples)."""
    fields = {name: [] for name in ("audience", "topics", "trusted_sources", "voice_samples", "hard_rules")}
    profile = SimpleNamespace(name="AAAAA", business_facts={}, public_info={}, description=None, rule_data={}, **fields)
    setattr(profile, field_name, value if field_name == "description" else [value])
    return profile


@given(profile=profiles())
# Private values that are pieces of the field name the check reports; both failed the old substring oracle.
@example(profile=_only("audience", "audie"))
@example(profile=_only("description", "descr"))
@settings(max_examples=100, deadline=None)
def test_the_check_agrees_with_the_function(profile):
    assume(_independent(profile))
    private = private_values(profile)
    assume(private)
    field_name, values = next(iter(private.items()))
    value = values[0]
    context = CheckContext({}, ("en",), (), None, private_values=private, public_values=tuple(public_facts(profile).values()))
    result = get_check("no_private_facts").check(f"x {value} y", [], None, context)  # type: ignore[arg-type]
    assert not result.passed
    # Exact oracle: the result holds field names and one fixed sentence, never a value. A substring search for the value
    # failed by chance whenever the value was a piece of a field name ("audie" in "audience", "descr" in "description").
    assert set(result.data) == {"fields"}
    assert field_name in result.data["fields"] and set(result.data["fields"]) <= set(PRIVATE_CONTENT_FIELDS)
    assert result.reason == "The text contains private information of the business."
    assert get_check("no_private_facts").check("nothing here", [], None, context).passed  # type: ignore[arg-type]


def test_every_profile_column_is_classified_so_a_new_field_cannot_become_public_by_accident():
    columns = set(BusinessProfile.__table__.columns.keys()) - set(BOOKKEEPING_FIELDS)
    public = set(PUBLIC_PROFILE_FIELDS)
    private = set(PRIVATE_CONTENT_FIELDS) | set(PRIVATE_SETTING_FIELDS)
    assert public & private == set()
    assert columns == public | private, f"classify these profile fields: {sorted(columns ^ (public | private))}"


def test_only_the_allowlisted_fields_reach_the_projection():
    profile = SimpleNamespace(
        name="Acme Roofing",
        business_facts={"phone": "415-555-0100"},
        public_info={"services": ["roof repair"], "hours": ["Mon-Fri 8-5"], "areas": ["Oakland"]},
        description="private description",
        rule_data={"license_number": "LIC-1"},
        voice_samples=["private voice"],
    )
    facts = public_facts(profile)
    assert facts.values() == ("Acme Roofing", "415-555-0100", "roof repair", "Mon-Fri 8-5", "Oakland")
    context = public_context(profile)
    assert "private" not in context and "LIC-1" not in context
    assert "Phone: 415-555-0100" in context and "Hours: Mon-Fri 8-5" in context


def test_description_is_private_until_the_owner_marks_it_public():
    profile = SimpleNamespace(name="Acme", business_facts={}, public_info={}, description="We started in a garage in 1999")
    assert "garage" not in public_context(profile)
    assert leaked_private_values("We started in a garage in 1999", profile) == ["description"]


def test_a_private_text_that_contains_the_business_name_is_still_a_leak():
    profile = SimpleNamespace(
        name="Acme Roofing", business_facts={}, public_info={}, voice_samples=["Acme Roofing never discloses supplier Zentrix"]
    )
    assert leaked_private_values("Acme Roofing never discloses supplier Zentrix", profile) == ["voice_samples"]
    assert leaked_private_values("Acme Roofing is in Oakland", profile) == []


def test_a_private_value_that_is_also_public_is_not_a_leak():
    profile = SimpleNamespace(name="Acme", business_facts={"phone": "415-555-0100"}, public_info={}, topics=["415-555-0100"])
    assert leaked_private_values("call 415-555-0100", profile) == []


def test_short_values_are_not_scanned():
    profile = SimpleNamespace(name="Acme", business_facts={}, public_info={}, rule_data={"state": "CA"})
    assert private_values(profile) == {}
