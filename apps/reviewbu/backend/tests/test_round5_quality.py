"""Round 5: the four quality problems the owner's run with the real model showed (language, a stray number, a blank slot, an unlisted
website and an unfilled contact). Each has its own tests here. No database, no network."""
from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer
from agentbu.tools.facts import public_facts
from app_support import BUSINESS_ID, PUBLIC_PHONE, REPO, Harness, model_reply, profile_object
from reviewbu import service
from reviewbu.checks import check_reply, number_problems
from reviewbu.language import detect
from reviewbu.prompt import build_messages
from reviewbu.schemas import DraftIn
from reviewbu.tidy import find_slots, find_unlisted_claims, tidy_draft

PROFILE = profile_object()
FACTS = public_facts(PROFILE)
SPANISH_REVIEW = "Excelente trabajo con el fregadero. ¿Cuánto cobran normalmente por una visita? Quiero llamarlos otra vez."
ENGLISH_REPLY = "We thank you for the kind words! We are always happy to help. Please call us at (555) 555-0101."
SPANISH_REPLY = "¡Gracias por tus palabras! Nos alegra haber ayudado. Puedes llamarnos al (555) 555-0101."


async def create(h: Harness, profile=PROFILE, **body):
    return await service.create_reply(
        h.store, DraftIn(**body), business_id=BUSINESS_ID, profile=profile, get_components=h.get_components,
        take_slot=h.take_slot, limits=h.limits, demo=False,
    )


async def check(text, *, rating=None, profile=PROFILE):
    return await check_reply(text, language="en", profile=profile, rating=rating, reviewer_name=None,
                             reviewer=FakePriceReviewer(), business_id=BUSINESS_ID)


# -- 1. the language of the draft ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,language", [
    (SPANISH_REVIEW, "es"), (SPANISH_REPLY, "es"), ("Muy decepcionado. Llegaron tarde y dejaron todo sucio.", "es"),
    (ENGLISH_REPLY, "en"), ("Very disappointed. They came late and left the floor dirty.", "en"),
    ("Hola", None), ("Ana", None), ("", None), ("5 5 5", None),
])
def test_the_language_check_reads_a_few_words_and_the_letters_only_spanish_uses(text, language):
    assert detect(text) == language


@settings(max_examples=100, deadline=None)
@given(sentences=st.lists(st.sampled_from([SPANISH_REPLY, "Gracias por la reseña, estamos para ayudarte.", "Lamentamos que la visita no haya sido de tu agrado."]), min_size=1, max_size=3))
def test_spanish_sentences_are_never_read_as_english(sentences):
    assert detect(" ".join(sentences)) == "es"


async def test_a_spanish_review_with_the_same_as_the_review_choice_gets_a_spanish_reply_by_asking_once_more():
    client = FakeNebiusClient([model_reply(ENGLISH_REPLY, "en"), model_reply(SPANISH_REPLY, "es")])
    h = Harness(client=client)
    out = await create(h, review=SPANISH_REVIEW)
    assert out.outcome == "drafted" and out.language == "es" and out.reply.draft == SPANISH_REPLY
    assert len(client.calls) == 2 and "write in \"es\"" in client.calls[1].messages[0]["content"]
    assert h.slots == 1  # the second call is the same draft attempt, not a second slot


async def test_the_models_language_field_alone_is_not_trusted():
    client = FakeNebiusClient([model_reply(ENGLISH_REPLY, "es"), model_reply(SPANISH_REPLY, "es")])  # says "es", writes English
    out = await create(Harness(client=client), review=SPANISH_REVIEW)
    assert out.outcome == "drafted" and out.reply.draft == SPANISH_REPLY and len(client.calls) == 2


async def test_when_the_second_try_is_still_in_the_wrong_language_the_owner_is_told_and_nothing_is_stored():
    h = Harness(client=FakeNebiusClient(default=model_reply(ENGLISH_REPLY, "en")))
    out = await create(h, review=SPANISH_REVIEW)
    assert out.outcome == "refused" and out.rules == ["language_mismatch"] and out.language == "es"
    assert h.store.items == {} and len(h.pieces.client.calls) == 2


async def test_a_reply_in_the_reviews_language_is_asked_for_once_and_the_owners_choice_wins():
    h = Harness(client=FakeNebiusClient(default=model_reply(ENGLISH_REPLY, "en")))
    assert (await create(h, review="Great sink work, thank you so much for the visit.")).language == "en"
    assert len(h.pieces.client.calls) == 1
    chosen = Harness(client=FakeNebiusClient(default=model_reply(ENGLISH_REPLY, "en")))
    out = await create(chosen, review=SPANISH_REVIEW, language="en")  # the owner chose English for a Spanish review
    assert out.outcome == "drafted" and out.language == "en" and len(chosen.pieces.client.calls) == 1


async def test_an_unclear_review_is_not_checked_against_a_language_and_the_models_choice_stands():
    h = Harness(client=FakeNebiusClient(default=model_reply(SPANISH_REPLY, "es")))
    out = await create(h, review="Ana 5")
    assert out.outcome == "drafted" and out.language == "es" and len(h.pieces.client.calls) == 1


# -- 2. a stray number --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Thank you for your kind words! We're glad we could help. Let us know if you need anything else. 5",
    "Thank you! 5", "Gracias por todo.\n5", "We are glad to help. We have 5 more ideas.",
])
async def test_the_rating_alone_or_outside_a_phrase_about_stars_does_not_pass(text):
    verdict = await check(text, rating=5)
    assert not verdict.accepted and "number:stray" in verdict.rules


@pytest.mark.parametrize("text", [
    "Thank you for the 5 stars!", "Thanks for the 5-star review.", "¡Gracias por las 5 estrellas!", "Thanks for 5 \u2605 and the kind words.",
    "We are open Monday to Friday, 8 am to 5 pm.", "Estamos de lunes a viernes, de 8 am a 5 pm.",
])
async def test_the_rating_in_a_stars_phrase_and_public_hours_pass(text):
    assert (await check(text, rating=5)).accepted


async def test_a_public_number_alone_in_its_sentence_is_stray_and_an_invented_one_is_uncovered():
    assert number_problems("Thanks. 8", FACTS, None) == ["number:stray"]
    assert number_problems("We have 20 years of work", FACTS, 5) == ["number:uncovered"]
    assert number_problems("Thank you, 5 stars!", FACTS, 4) == ["number:uncovered"]


@settings(max_examples=100, deadline=None)
@given(rating=st.integers(1, 5), lead=st.sampled_from(["Thank you!", "We are glad we could help.", "Gracias por todo."]), tail=st.sampled_from(["", " ", "\n"]))
def test_a_number_left_at_the_end_never_passes_for_any_rating(rating, lead, tail):
    assert "number:stray" in number_problems(f"{lead} {rating}{tail}", FACTS, rating)


# -- 3. an empty slot ---------------------------------------------------------------------------------------------------------------

def test_a_blank_left_for_a_name_is_cleaned_and_a_greeting_with_nothing_after_it_is_dropped():
    assert tidy_draft("We are so glad you like the caulking, ! Thank you.", FACTS) == "We are so glad you like the caulking! Thank you."
    assert tidy_draft("We are glad , thank you ,.", FACTS) == "We are glad, thank you."
    assert tidy_draft("Hi - We are sorry to hear that.", FACTS) == "We are sorry to hear that."
    assert tidy_draft("Hola - lamentamos lo ocurrido.", FACTS) == "Lamentamos lo ocurrido."
    assert tidy_draft("Hi, Maria! Thank you.", FACTS) == "Hi, Maria! Thank you."  # a greeting with a name is left alone


@pytest.mark.parametrize("text,rule", [
    ("Thank you, {name}, for the review.", "placeholder"), ("Thank you [name]!", "placeholder"), ("Thanks <name>.", "placeholder"),
    ("Thanks (). Bye.", "placeholder"), ("Great caulking, ! Thanks.", "blank"), ("Great work , thanks.", "blank"), ("Hi - we are sorry.", "blank"),
])
async def test_what_cannot_be_cleaned_is_found_and_refused_in_any_text(text, rule):
    assert rule in find_slots(text)
    assert f"slot:{rule}" in (await check(text)).rules


def test_ordinary_punctuation_is_not_a_blank():
    for text in ("Thank you, Maria! We are glad.", "Open Monday to Friday, 8 am to 5 pm.", "Sí, claro: llámanos."):
        assert find_slots(text) == []


async def test_a_draft_with_a_blank_is_stored_clean():
    h = Harness(client=FakeNebiusClient(default=model_reply("We are so glad you are happy with the bathroom caulking, ! Thank you for your kind words.")))
    out = await create(h, review="Great job on the bathroom caulking!")
    assert out.outcome == "drafted" and ", !" not in out.reply.draft and "caulking! Thank you" in out.reply.draft


# -- 4. a website the business does not have, and a contact with no number -------------------------------------------------------------

def test_the_demo_business_has_no_public_website_or_email_so_the_checks_apply_to_it():
    profile = next((REPO / "agentbu" / "industries").glob("*/businesses/demo-*/profile.json"))
    facts = json.loads(profile.read_text(encoding="utf-8"))["profile"]["business_facts"]
    assert set(facts) == {"phone"}


async def test_a_website_the_business_has_not_made_public_is_refused_and_a_listed_one_is_allowed():
    for text in ("Give us a call or visit our website for more information.", "Visítanos en nuestro sitio web.", "Find us online!"):
        assert "claim:website" in (await check(text)).rules
    listed = profile_object(business_facts={"phone": PUBLIC_PHONE, "website": "https://shop.example"})
    assert (await check("Give us a call or visit our website for more information.", profile=listed)).accepted
    assert "claim:email" in (await check("Send us an email any time.")).rules
    assert find_unlisted_claims("Thank you for the review.", FACTS) == []


async def test_a_draft_that_invents_a_website_is_refused_in_the_service_and_not_stored():
    h = Harness(client=FakeNebiusClient(default=model_reply("Thank you, Maria! Call (555) 555-0101 or visit our website for more information.")))
    out = await create(h, review="Door works.")
    assert out.outcome == "refused" and "claim:website" in out.rules and h.store.items == {}


def test_the_prompt_forbids_an_invented_website_a_bare_public_line_a_greeting_with_a_dash_and_a_lone_number():
    content = build_messages(PROFILE, None, "x", 5, None)[0]["content"]
    for phrase in ("never say \"visit our website\"", "never \"our public line\"", "never a greeting followed by a dash", "never a number on its own", "copy it exactly"):
        assert phrase in content


def test_an_invitation_to_use_the_public_line_gets_the_public_phone_or_email_and_no_contact_means_no_change():
    assert tidy_draft("Contact us through our public line.", FACTS) == f"Contact us at {PUBLIC_PHONE}."
    assert tidy_draft("Escríbenos por nuestra línea pública.", FACTS) == f"Escríbenos al {PUBLIC_PHONE}."
    assert tidy_draft("Reach out via our public contact if you like.", FACTS) == f"Reach out at {PUBLIC_PHONE} if you like."
    email_only = public_facts(profile_object(business_facts={"email": "hello@shop.example"}))
    assert tidy_draft("Contact us through our public line.", email_only) == "Contact us at hello@shop.example."
    none = public_facts(profile_object(business_facts={}))
    assert tidy_draft("Contact us through our public line.", none) == "Contact us through our public line."


async def test_the_public_phone_the_tidy_step_writes_passes_the_checks():
    h = Harness(client=FakeNebiusClient(default=model_reply("Thank you for the kind words! Contact us through our public line.")))
    out = await create(h, review="Nice work.")
    assert out.outcome == "drafted" and PUBLIC_PHONE in out.reply.draft and "public line" not in out.reply.draft
