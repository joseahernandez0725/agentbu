"""The quote fields (Requirement 6): shapes, presence in the customer's own turns, and no street address."""
from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentbu.tools.normalize import normalize
from supportbu.quote_fields import QuoteFields, area_is_safe, check_fields, clean, summary_of

TYPED = ["I need a leaking faucet fixed in San José next week. I'm Ana Pérez, call me at (408) 555-0142 or ana@example.com"]


def test_valid_fields_typed_by_the_customer_are_kept():
    checked = check_fields(
        {"job": "Fix a leaking faucet", "area": "San José", "when": "next week", "name": "Ana Pérez",
         "phone": "(408) 555-0142", "email": "ana@example.com"},
        TYPED,
    )
    assert checked.rejected == ()
    assert checked.fields.complete and checked.fields.contact == "(408) 555-0142"


@pytest.mark.parametrize("area", ["123 Main St", "Apt 4, San Jose", "1 Infinite Loop", "95112 and 95113", "Suite 200"])
def test_a_street_address_shaped_area_is_refused(area):
    assert not area_is_safe(area)
    assert "area" in check_fields({"area": area}, [area]).rejected


@pytest.mark.parametrize("area", ["Bay Area", "San José", "95112", "Santa Clara 95050", "Willow Glen"])
def test_an_area_or_a_zip_code_is_accepted(area):
    assert area_is_safe(area)
    assert check_fields({"area": area}, [f"it is in {area}"]).fields.area == area


def test_a_contact_the_customer_did_not_type_is_dropped():
    checked = check_fields({"name": "Bob Stone", "phone": "(650) 555-0199", "email": "bob@example.com"}, ["Hi, I need help"])
    assert checked.fields.as_dict() == {} and set(checked.rejected) == {"name", "phone", "email"}


def test_a_phone_is_matched_by_its_digits_in_any_format():
    assert check_fields({"phone": "408-555-0142"}, ["call 408 555 0142"]).fields.phone == "408-555-0142"
    assert check_fields({"phone": "408-555"}, ["call 408-555"]).fields.phone is None  # too few digits


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "two@@example.com", "spaces in@example.com"])
def test_a_bad_email_is_refused(email):
    assert check_fields({"email": email}, [email]).fields.email is None


def test_job_and_when_need_no_presence_but_a_length():
    assert check_fields({"job": "Re-caulk the tub", "when": "soon"}, []).fields.as_dict() == {"job": "Re-caulk the tub", "when": "soon"}
    assert check_fields({"job": "ok", "when": "x" * 201}, []).fields.as_dict() == {}


def test_control_characters_are_removed_and_spaces_collapsed():
    assert clean("Ana\u0000\u202e   Pérez\n") == "Ana Pérez"


def test_the_missing_steps_come_in_order_and_a_contact_is_a_phone_or_an_email():
    assert QuoteFields().missing() == ("job", "area", "when", "name", "contact")
    assert QuoteFields(job="j", area="a", when="w", name="n", email="e@x.io").complete
    assert QuoteFields(job="j", name="n", phone="1").reachable and not QuoteFields(job="j", name="n").reachable


def test_the_summary_is_built_by_code_and_bounded():
    assert summary_of(QuoteFields(job="Fix a door", area="Sunnyvale", when="Monday")) == "Fix a door, Sunnyvale, Monday"
    assert len(summary_of(QuoteFields(job="j" * 200, area="a" * 80, when="w" * 200))) == 200


# Property P3 (required): whatever the model proposes, a kept field is valid, appears where it must, and no area looks like an address.
_word = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=60)
_proposed = st.fixed_dictionaries({
    name: st.one_of(st.none(), _word, st.from_regex(r"\(?\d{3}\)? ?\d{3}-\d{4}", fullmatch=True),
                    st.from_regex(r"[a-z]{1,8}@[a-z]{1,8}\.(com|org)", fullmatch=True),
                    st.from_regex(r"\d{1,5} [A-Z][a-z]{2,8} (St|Ave)", fullmatch=True))
    for name in ("job", "area", "when", "name", "phone", "email")
})


@given(proposed=_proposed, customer_texts=st.lists(_word, max_size=4), echo=st.booleans())
def test_p3_kept_fields_are_valid_typed_and_never_an_address(proposed, customer_texts, echo):
    texts = list(customer_texts)
    if echo:  # sometimes the customer did type what the model proposes
        texts.append(" ".join(v for v in proposed.values() if v))
    first = check_fields(proposed, texts)
    assert check_fields(proposed, texts) == first  # deterministic
    kept = first.fields
    for name, value in kept.as_dict().items():
        assert value == clean(value) and value
        if name == "area":
            assert area_is_safe(value)
        if name == "phone":
            digits = re.sub(r"\D", "", value)
            assert 10 <= len(digits) <= 15 and any(digits in re.sub(r"\D", "", t) for t in texts)
        if name in ("area", "name", "email"):
            assert any(normalize(value) in normalize(t) for t in texts)
