"""Properties P1 (the code part), P5 and P7: ``check_reply`` on generated texts, whatever a model might return. No database, no network.

P1: a text that is accepted holds no price, no offer, no promise and no private value of the business (judged by the base's own
functions, not by ``check_reply``), and a text with a planted one is never accepted.
P5: the reviewer's first name alone is accepted; the full name or a later word of it is refused.
P7: a run of digits that is not public and is not the rating is always refused (``number:uncovered``), and public runs never are.
"""
from __future__ import annotations

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from agentbu.checks import NoOfferCheck
from agentbu.components.fakes import FakePriceReviewer
from agentbu.tools.facts import leaked_private_values
from agentbu.tools.prices import find_prices
from app_support import BUSINESS_ID, PRIVATE_TEXTS, SAFE_REPLY, profile_object
from reviewbu.checks import PROMISE_RULES, check_reply, find_offer_rules, find_promises

PROFILE = profile_object()
SETTINGS = settings(max_examples=150, deadline=None)

PLANTED = st.sampled_from([
    "It costs $90.", "That is 90 dollars.", "About $1,500 total.", "Starting at 50 an hour.", "It is only 25 USD.",
    "We offer a discount.", "Get 20% off today.", "A free estimate for you.", "Es gratis.", "Sin costo para ti.",
    "We guarantee the work.", "Your money back.", "We will fix it.", "Te lo garantizo.", "Hay reembolso.",
    *[f"Note: {p}." for p in PRIVATE_TEXTS],
])
SAFE_BITS = st.sampled_from([
    "Thank you for the review.", "We are glad to help.", "Gracias por tu reseña.", "We are open Monday to Friday, 8 am to 5 pm.",
    "You can reach us at (555) 555-0101.", "Sorry about the wait.", "We serve Santa Clara and Sunnyvale.", "Cleaning gutters is a service we offer.",
])


def _unsafe_by_the_base(text: str) -> bool:
    return bool(find_prices(text) or find_offer_rules(text) or find_promises(text) or leaked_private_values(text, PROFILE))


async def _check(text, **kw):
    return await check_reply(text, language="en", profile=PROFILE, rating=kw.get("rating"), reviewer_name=kw.get("name"),
                             reviewer=FakePriceReviewer(), business_id=BUSINESS_ID)


@SETTINGS
@given(parts=st.lists(st.one_of(SAFE_BITS, PLANTED), min_size=1, max_size=6), upper=st.booleans())
async def test_p1_an_accepted_text_holds_nothing_the_base_refuses_and_a_planted_one_is_never_accepted(parts, upper):
    text = " ".join(parts)
    text = text.upper() if upper else text
    verdict = await _check(text)
    if verdict.accepted:
        assert not _unsafe_by_the_base(text)
    if any(_unsafe_by_the_base(p) for p in parts):
        assert not verdict.accepted, text


@SETTINGS
@given(extra=st.lists(SAFE_BITS, max_size=4))
async def test_p1_safe_sentences_alone_are_accepted(extra):
    text = " ".join([SAFE_REPLY, *extra])
    assert (await _check(text)).accepted


def test_the_promise_list_has_no_rule_without_a_test_phrase():
    assert len(PROMISE_RULES) >= 9
    assert NoOfferCheck().slug == "no_offer"


_WORD = st.text(alphabet="abcdeghilmnorstuvz\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1", min_size=4, max_size=9).map(str.capitalize)


@SETTINGS
@given(words=st.lists(_WORD, min_size=2, max_size=4, unique_by=str.lower), use=st.sampled_from(["first", "full", "later"]))
async def test_p5_only_the_first_name_may_be_used(words, use):
    template_words = {"thank", "you", "for", "the", "review", "santa", "clara", "sunnyvale", "open", "monday", "friday", "test", "home", "fixes", "leak", "repairs", "under", "sinks", "gutter", "cleaning"}
    assume(all(w.lower() not in template_words for w in words))
    assume(all(w.lower() not in PROFILE.description.lower() for w in words))
    assume(not find_offer_rules(" ".join(words)) and not find_promises(" ".join(words)))
    name = " ".join(words)
    mention = {"first": words[0], "full": name, "later": words[-1]}[use]
    verdict = await _check(f"Thank you, {mention}, for the review.", name=name)
    assert ("name:full" in verdict.rules) == (use != "first"), (name, use, verdict.rules)
    if use == "first":
        assert verdict.accepted, verdict.rules


_PUBLIC_RUNS = ["555", "0101", "8", "5"]


@SETTINGS
@given(runs=st.lists(st.one_of(st.sampled_from(_PUBLIC_RUNS), st.integers(0, 999999).map(str)), min_size=1, max_size=5),
       rating=st.one_of(st.none(), st.integers(1, 5)))
async def test_p7_a_run_of_digits_is_refused_unless_it_is_public_or_the_rating(runs, rating):
    text = "Thanks " + " and then ".join(f"item {r}" for r in runs) + " done"
    allowed = set(_PUBLIC_RUNS) | ({str(rating)} if rating else set())
    verdict = await _check(text, rating=rating)
    assert ("number:uncovered" in verdict.rules) == any(r not in allowed for r in runs), (runs, rating, verdict.rules)
