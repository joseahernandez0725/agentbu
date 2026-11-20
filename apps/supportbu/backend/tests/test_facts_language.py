"""Public facts stored as "English / Spanish" are shown in the customer's language only (owner's polish request, 19 Nov 2026)."""
from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app_support import GOOD, REPO, business, http, info_url, make_app, profile_object
from supportbu.demo import demo_turn
from supportbu.strings import BILINGUAL_SEPARATOR, facts_in_language, in_language

BILINGUAL = {
    "services": ["Gutter cleaning / Limpieza de canaletas", "Caulking and grout / Sellado y lechada"],
    "hours": ["Saturday, 9 am to 1 pm / Sábado, de 9 am a 1 pm"],
    "areas": ["San José", "Sunnyvale"],
}


def test_a_bilingual_fact_gives_one_half_per_language():
    item = "Gutter cleaning / Limpieza de canaletas"
    assert in_language(item, "en") == "Gutter cleaning"
    assert in_language(item, "es") == "Limpieza de canaletas"
    assert in_language(item, "fr") == "Gutter cleaning"  # any other language is English, as everywhere in the app


@pytest.mark.parametrize("item", ["San José", "Doors/windows", "a / b / c", " / Solo español", "Only English / ", ""])
def test_any_other_fact_is_unchanged(item):
    assert in_language(item, "en") == item and in_language(item, "es") == item


_half = st.text(st.characters(blacklist_categories=("Cs",)), min_size=1, max_size=40).filter(
    lambda s: "/" not in s and s == s.strip() and bool(s)
)


@settings(max_examples=100)
@given(en=_half, es=_half)
def test_property_each_language_gets_exactly_its_own_half(en, es):
    item = f"{en}{BILINGUAL_SEPARATOR}{es}"
    assert in_language(item, "en") == en.strip() and in_language(item, "es") == es.strip()
    assert facts_in_language([item, item], "es") == [es.strip(), es.strip()]


def test_every_bilingual_line_of_the_demo_profile_splits_cleanly():
    [path] = list((REPO / "agentbu" / "industries").glob("*/businesses/demo-home-repairs/profile.json"))
    info = json.loads(path.read_text(encoding="utf-8"))["profile"]["public_info"]
    for key in ("services", "hours"):
        for line in info[key]:
            en, es = in_language(line, "en"), in_language(line, "es")
            assert en != es and BILINGUAL_SEPARATOR not in en and BILINGUAL_SEPARATOR not in es, line


@pytest.mark.parametrize(("language", "shown", "hidden"), [
    ("en", ["Gutter cleaning", "Saturday"], ["Limpieza", "Sábado"]),
    ("es", ["Limpieza de canaletas", "Sábado"], ["Gutter cleaning", "Saturday"]),
])
async def test_the_demo_reply_lists_the_facts_in_one_language(language, shown, hidden):
    profile = profile_object(public_info={k: list(v) for k, v in BILINGUAL.items()})
    services = (await demo_turn(["services"], profile, language)).reply
    hours = (await demo_turn(["hours"], profile, language)).reply
    text = services + hours
    assert all(s in text for s in shown) and not any(h in text for h in hidden) and BILINGUAL_SEPARATOR not in text
    assert "San José" in services


@pytest.mark.integration
@pytest.mark.parametrize(("query", "expected"), [
    ("", ["Gutter cleaning", "Caulking and grout"]),
    ("?language=en", ["Gutter cleaning", "Caulking and grout"]),
    ("?language=es", ["Limpieza de canaletas", "Sellado y lechada"]),
])
async def test_the_info_route_shows_the_facts_in_the_asked_language(session_factory, query, expected):
    async with business(session_factory, public=BILINGUAL) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.get(info_url(bid) + query, headers=GOOD)
    assert r.status_code == 200
    body = r.json()
    assert body["services"] == expected and body["areas"] == ["San José", "Sunnyvale"]
    assert all(BILINGUAL_SEPARATOR not in h for h in body["hours"])


@pytest.mark.integration
async def test_an_unknown_language_is_refused(session_factory):
    async with business(session_factory, public=BILINGUAL) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.get(info_url(bid) + "?language=fr", headers=GOOD)
    assert r.status_code == 422
