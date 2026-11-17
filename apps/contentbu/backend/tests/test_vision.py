"""Construction task 3.4: the vision component, the description guard and Property K5. No network, no database."""
from __future__ import annotations

import base64
import json
from uuid import uuid4

import httpx
import openai
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from agentbu.testing.nebius_support import FakeOpenAI, FakeSink, completion, make_settings

from contentbu.components import FakeNebiusClient, FakePhotoDescriber, NebiusPhotoDescriber
from agentbu.components.nebius import NebiusAPIError, NebiusClient, NebiusParseError, NebiusTimeoutError
from contentbu.components.vision import PhotoDescription, build_vision_prompt
from agentbu.config import DEFAULT_MODEL_RATES, DEFAULT_VISION_MODEL
from contentbu.services.photo_guard import describe_honestly, description_violations, strip_sentences

JPEG = b"\xff\xd8\xff fake jpeg bytes"
TRADE = frozenset({"HVAC", "PVC", "GFCI"})


# -- the Nebius describer -----------------------------------------------------------------------------------------
async def test_the_describer_sends_one_image_url_data_url_and_one_vision_call():
    fake = FakeNebiusClient(default={"description": "A copper pipe."})
    describer = NebiusPhotoDescriber(fake, make_settings(), business_id=uuid4())
    assert await describer.describe(JPEG, "a note") == "A copper pipe."
    (call,) = fake.calls
    assert call.purpose == "vision" and call.model_id == DEFAULT_VISION_MODEL
    assert call.response_schema is PhotoDescription
    parts = call.messages[0]["content"]
    images = [p for p in parts if p["type"] == "image_url"]
    assert len(images) == 1
    url = images[0]["image_url"]["url"]
    assert url == "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
    text = next(p["text"] for p in parts if p["type"] == "text")
    assert "Owner's note: a note" in text and "cannot tell" in text


def test_the_describer_is_told_not_to_restate_or_mention_the_note():
    for note in ("", "a note"):
        prompt = build_vision_prompt(note, [])
        assert "Do not restate, quote or mention the owner's note" in prompt


async def test_avoid_terms_are_named_in_the_retry_prompt():
    assert "Kohler" in build_vision_prompt("", ["Kohler", "12"]) and "12" in build_vision_prompt("", ["12"])
    assert "No owner's note" in build_vision_prompt("", [])


async def test_only_the_call_row_is_logged_and_reasoning_is_off():
    sink = FakeSink()
    openai_fake = FakeOpenAI(completion(json.dumps({"description": "A secret description."}), 2500, 65))
    client = NebiusClient(make_settings(), client=openai_fake, log_sink=sink)
    describer = NebiusPhotoDescriber(client, make_settings(), business_id=uuid4())
    await describer.describe(JPEG, "private note")
    ((_, entry),) = sink.rows
    assert entry.purpose == "vision" and entry.model_id == DEFAULT_VISION_MODEL
    assert (entry.input_tokens, entry.output_tokens) == (2500, 65)
    assert "private note" not in repr(entry) and "secret description" not in repr(entry)
    (sent,) = openai_fake.calls
    assert sent["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert sent["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("error", [NebiusAPIError(), NebiusTimeoutError(), NebiusParseError()])
async def test_a_client_error_raises_the_existing_nebius_error_type(error):
    describer = NebiusPhotoDescriber(FakeNebiusClient.failing(error), make_settings(), business_id=uuid4())
    with pytest.raises(type(error)):
        await describer.describe(JPEG, "")


async def test_a_real_client_maps_provider_errors_to_nebius_errors():
    boom = openai.APIConnectionError(request=httpx.Request("POST", "http://x.invalid"))
    client = NebiusClient(make_settings(), client=FakeOpenAI(boom, boom))
    describer = NebiusPhotoDescriber(client, make_settings(), business_id=uuid4())
    with pytest.raises(NebiusAPIError):
        await describer.describe(JPEG, "")


# -- the guard: examples ----------------------------------------------------------------------------------------------
def test_the_vision_model_has_a_published_rate_and_reasoning_off_by_default():
    assert DEFAULT_VISION_MODEL in DEFAULT_MODEL_RATES
    assert make_settings().reasoning_enabled("vision") is False


def test_digits_must_come_from_the_note():
    assert description_violations("A wall with 12 studs.", "", TRADE) == ["12"]
    assert description_violations("A wall with 12 studs.", "we set 12 studs", TRADE) == []
    assert description_violations("Cut at 2.5 inches.", "2.5", TRADE) == []  # runs 2 and 5 are in the note
    assert description_violations("Cut at 2.5 inches.", "", TRADE) == ["2", "5"]


def test_capitalized_words_mid_sentence_must_come_from_the_note_or_the_trade_terms():
    assert description_violations("The sink has a Kohler faucet.", "", TRADE) == ["Kohler"]
    assert description_violations("The sink has a Kohler faucet.", "new kohler faucet", TRADE) == []
    assert description_violations("An HVAC duct and a PVC drain.", "", TRADE) == []
    assert description_violations("A duct for the HVAC unit in Hayward.", "", frozenset()) == ["HVAC", "Hayward"]
    assert description_violations("Se instaló en Peña Blanca.", "", TRADE) == ["Peña", "Blanca"]
    # the first word of a sentence is never judged; single letters are not words
    assert description_violations("Copper pipe. Valve below. A new unit.", "", TRADE) == []


def test_strip_sentences_removes_only_the_offending_sentences():
    text = "A copper pipe. The faucet is a Kohler. It has 3 valves.\nA clean joint."
    violations = description_violations(text, "", TRADE)
    assert violations == ["Kohler", "3"]
    assert strip_sentences(text, violations) == "A copper pipe.\nA clean joint."
    assert description_violations(strip_sentences(text, violations), "", TRADE) == []


# -- K5 -------------------------------------------------------------------------------------------------------------------------
_WORDS = st.sampled_from(
    ["pipe", "valve", "Kohler", "Hayward", "HVAC", "PVC", "the", "a", "wall", "Peña", "12", "3.5", "Garcia", "sink", "x"]
)
_SENTENCE = st.lists(_WORDS, min_size=1, max_size=8).map(lambda ws: " ".join(ws) + ".")
_TEXT = st.lists(_SENTENCE, max_size=6).map(" ".join)
_NOTE = st.lists(_WORDS, max_size=6).map(" ".join)


def _assert_honest(description: str, note: str, trade: frozenset[str]) -> None:
    import re

    note_digits = set(re.findall(r"\d+", note))
    assert set(re.findall(r"\d+", description)) <= note_digits
    allowed = {w.lower() for w in re.findall(r"[^\W\d_]+", note)} | {t.lower() for t in trade}
    for line in re.split(r"(?<=[.!?])\s+|\n+", description):
        for i, word in enumerate(re.findall(r"[^\W\d_]+", line)):
            if i > 0 and len(word) >= 2 and word[0].isupper():
                assert word.lower() in allowed, (word, description)


# Feature: construction, Property K5
@settings(max_examples=200, deadline=None)
@given(first=_TEXT, second=_TEXT, note=_NOTE, trade=st.frozensets(st.sampled_from(["HVAC", "PVC", "Hayward"])))
async def test_k5_the_stored_description_is_honest_and_the_describer_is_called_at_most_twice(first, second, note, trade):
    describer = FakePhotoDescriber([first], default=second)
    stored = await describe_honestly(describer, JPEG, note, trade)
    _assert_honest(stored, note, trade)
    assert 1 <= len(describer.calls) <= 2
    # a clean first answer is kept as is and needs no second call
    if not description_violations(first, note, trade):
        assert len(describer.calls) == 1 and stored == first.strip()
    else:
        assert describer.calls[1][1] == tuple(description_violations(first, note, trade))  # the retry names them


# Feature: construction, Property K5
@settings(max_examples=100, deadline=None)
@given(text=_TEXT, note=_NOTE)
def test_k5_stripping_leaves_no_violation(text, note):
    violations = description_violations(text, note, TRADE)
    _assert_honest(strip_sentences(text, violations), note, TRADE)
