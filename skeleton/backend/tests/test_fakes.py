"""Tests for the fake components themselves (task 5.3). Requirements: 3.1, 7.1, 10.3, 17.1-17.3."""

from __future__ import annotations

import inspect
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from contentbu.components import (
    AdvisoryFlag,
    BusinessContext,
    Classification,
    Classifier,
    FakeClassifier,
    FakeGenerator,
    FakeIdeaGenerator,
    FakeLLMReviewer,
    FakeNebiusClient,
    FakeScriptExhaustedError,
    Generator,
    IdeaConcept,
    IdeaGenerator,
    LLMReviewer,
    canned_post,
)
from contentbu.components.nebius import (
    NebiusAPIError,
    NebiusClient,
    NebiusParseError,
    NebiusResponse,
    NebiusTimeoutError,
)
from contentbu.schemas import RawPost

CTX = BusinessContext(topics=("tax",), audience=("owners",))
BIZ = uuid4()


def _gen_args(**over):
    args = dict(
        idea=object(),
        captures=[object()],
        profile=object(),
        memory=object(),
        network=object(),
        style_pack=object(),
    )
    args.update(over)
    return args


async def _complete(client, schema=None):
    return await client.complete(
        messages=[{"role": "user", "content": "hi"}],
        response_schema=schema,
        model_id="m",
        purpose="p",
        business_id=BIZ,
    )


# -- protocol conformance ----------------------------------------------------


@pytest.mark.parametrize(
    ("proto", "fake"),
    [
        (Classifier, FakeClassifier()),
        (Generator, FakeGenerator()),
        (LLMReviewer, FakeLLMReviewer()),
        (IdeaGenerator, FakeIdeaGenerator()),
    ],
)
def test_fakes_satisfy_protocols(proto, fake):
    assert isinstance(fake, proto)


def test_fake_nebius_client_has_real_complete_signature():
    real = inspect.signature(NebiusClient.complete)
    fake = inspect.signature(FakeNebiusClient.complete)
    assert list(real.parameters) == list(fake.parameters)
    for name, p in real.parameters.items():
        assert fake.parameters[name].kind == p.kind
    assert inspect.iscoroutinefunction(FakeNebiusClient.complete)


# -- FakeClassifier ----------------------------------------------------------


async def test_classifier_consumes_queue_in_order_and_spies():
    c = FakeClassifier([Classification.PERSONAL, Classification.BUSINESS_RELEVANT])
    assert await c.classify("a", CTX) is Classification.PERSONAL
    assert await c.classify("b", CTX) is Classification.BUSINESS_RELEVANT
    assert c.contents == ["a", "b"]
    assert c.contexts == [CTX, CTX]
    assert c.call_count == 2 and c.remaining == 0


async def test_classifier_unused_records_nothing():
    c = FakeClassifier(default=Classification.PERSONAL)
    assert c.contents == [] and c.call_count == 0


async def test_classifier_default_callable_and_exhaustion():
    c = FakeClassifier(
        [Classification.PERSONAL],
        default=lambda content, ctx: (
            Classification.PERSONAL if "private" in content else Classification.BUSINESS_RELEVANT
        ),
    )
    assert await c.classify("x", CTX) is Classification.PERSONAL  # queue first
    assert await c.classify("my private life", CTX) is Classification.PERSONAL
    assert await c.classify("invoice", CTX) is Classification.BUSINESS_RELEVANT

    empty = FakeClassifier()
    with pytest.raises(FakeScriptExhaustedError, match="FakeClassifier.*exhausted"):
        await empty.classify("z", CTX)
    assert empty.contents == ["z"]  # still recorded


async def test_classifier_can_raise_scripted_error():
    c = FakeClassifier([NebiusTimeoutError(), Classification.PERSONAL])
    with pytest.raises(NebiusTimeoutError):
        await c.classify("a", CTX)
    assert await c.classify("a", CTX) is Classification.PERSONAL


@given(st.lists(st.sampled_from(list(Classification)), max_size=20))
async def test_classifier_queue_order_property(labels):
    c = FakeClassifier(labels)
    got = [await c.classify(str(i), CTX) for i in range(len(labels))]
    assert got == labels
    assert c.contents == [str(i) for i in range(len(labels))]


# -- FakeGenerator -----------------------------------------------------------


async def test_generator_returns_scripted_posts_and_records_payload():
    p1 = canned_post("one", [uuid4()])
    p2 = canned_post("two", ["not-a-uuid", str(uuid4())])
    g = FakeGenerator([p1, p2])
    a1, a2 = _gen_args(), _gen_args()
    assert await g.generate(**a1) is p1
    assert await g.generate(**a2) is p2
    assert len(g.calls) == 2
    first = g.calls[0]
    for key, value in a1.items():
        assert getattr(first, key) is value
    assert g.calls[1].memory is a2["memory"]
    assert p2.claims[0].source_capture_id == "not-a-uuid"  # malformed kept verbatim


async def test_generator_callable_step_sees_payload_and_with_sources_default():
    seen = {}

    def step(**kw):
        seen.update(kw)
        return RawPost(post_text="dyn")

    g = FakeGenerator([step])
    args = _gen_args()
    assert (await g.generate(**args)).post_text == "dyn"
    assert seen["memory"] is args["memory"]

    ids = [uuid4(), "junk"]
    g2 = FakeGenerator.with_sources("t", ids)
    for _ in range(3):
        post = await g2.generate(**_gen_args())
        assert [c.source_capture_id for c in post.claims] == [str(ids[0]), "junk"]


async def test_generator_raises_scripted_error_then_exhausts():
    g = FakeGenerator([NebiusParseError(), canned_post("ok")])
    with pytest.raises(NebiusParseError):
        await g.generate(**_gen_args())
    assert (await g.generate(**_gen_args())).post_text == "ok"
    with pytest.raises(FakeScriptExhaustedError, match="FakeGenerator"):
        await g.generate(**_gen_args())
    assert len(g.calls) == 3


# -- FakeIdeaGenerator -------------------------------------------------------


async def test_idea_generator_default_scripted_and_spy():
    ig = FakeIdeaGenerator([IdeaConcept(concept="first")])
    cap = object()
    assert (await ig.generate(cap, CTX)).concept == "first"
    assert (await ig.generate(cap, CTX)).concept == "Canned idea"
    assert ig.calls == [(cap, CTX), (cap, CTX)]


async def test_idea_generator_strict_exhaustion_and_error():
    ig = FakeIdeaGenerator([NebiusAPIError()], default=_UNSET_FOR_TEST)
    with pytest.raises(NebiusAPIError):
        await ig.generate(object(), CTX)


async def test_idea_generator_exhaustion_error():
    from contentbu.components import fakes

    ig = FakeIdeaGenerator(default=fakes._UNSET)
    with pytest.raises(FakeScriptExhaustedError, match="FakeIdeaGenerator"):
        await ig.generate(object(), CTX)


_UNSET_FOR_TEST = IdeaConcept(concept="unused")


# -- FakeLLMReviewer ---------------------------------------------------------


async def test_reviewer_default_no_flags_scripted_sets_and_spy():
    flag = AdvisoryFlag(rule="r", reason="why")
    r = FakeLLMReviewer([[flag], []])
    sp = object()
    assert await r.review("a", sp) == [flag]
    assert await r.review("b", sp) == []
    assert await r.review("c", sp) == []  # default: no flags
    assert [c[0] for c in r.calls] == ["a", "b", "c"]
    assert r.calls[0][1] is sp


@given(st.text(max_size=50))
async def test_reviewer_flag_every_post(text):
    r = FakeLLMReviewer.flag_every_post(rule="x", reason="y")
    flags = await r.review(text, object())
    assert flags == [AdvisoryFlag(rule="x", reason="y")]


async def test_reviewer_returns_copy_and_can_raise():
    shared = [AdvisoryFlag(rule="r", reason="y")]
    r = FakeLLMReviewer(default=shared)
    out = await r.review("t", object())
    out.append(AdvisoryFlag(rule="z", reason="z"))
    assert len(shared) == 1
    r.push(NebiusAPIError())
    with pytest.raises(NebiusAPIError):
        await r.review("t", object())


# -- FakeNebiusClient --------------------------------------------------------


class Verdict(BaseModel):
    classification: str


async def test_nebius_returns_canned_response_and_spies():
    n = FakeNebiusClient([{"classification": "personal"}])
    resp = await _complete(n)
    assert isinstance(resp, NebiusResponse)
    assert resp.parsed == {"classification": "personal"}
    assert resp.model_id == "m"
    call = n.calls[0]
    assert (call.model_id, call.purpose, call.business_id) == ("m", "p", BIZ)
    assert call.messages == [{"role": "user", "content": "hi"}]


async def test_nebius_validates_dict_into_schema_class():
    n = FakeNebiusClient([{"classification": "x"}, {"wrong": 1}])
    ok = await _complete(n, Verdict)
    assert isinstance(ok.parsed, Verdict) and ok.parsed.classification == "x"
    with pytest.raises(NebiusParseError):
        await _complete(n, Verdict)


async def test_nebius_passes_through_prebuilt_response_and_model_instances():
    ready = NebiusResponse(
        parsed={"a": 1},
        raw_text="{}",
        model_id="z",
        input_tokens=1,
        output_tokens=2,
        estimated_cost=0,  # type: ignore[arg-type]
        latency_ms=3,
    )
    n = FakeNebiusClient([ready, Verdict(classification="v")])
    assert await _complete(n) is ready
    assert (await _complete(n)).parsed == Verdict(classification="v")


@pytest.mark.parametrize("err", [NebiusTimeoutError, NebiusParseError, NebiusAPIError])
async def test_nebius_raises_on_demand(err):
    n = FakeNebiusClient.failing(err())
    for _ in range(3):
        with pytest.raises(err):
            await _complete(n)
    assert len(n.calls) == 3


async def test_nebius_helper_constructors():
    with pytest.raises(NebiusTimeoutError):
        await _complete(FakeNebiusClient.timeout())
    with pytest.raises(NebiusParseError):
        await _complete(FakeNebiusClient.parse_error())
    with pytest.raises(NebiusAPIError):
        await _complete(FakeNebiusClient.api_error())


async def test_nebius_raise_once_then_succeed():
    n = FakeNebiusClient.raise_once_then(NebiusTimeoutError(), {"ok": True})
    with pytest.raises(NebiusTimeoutError):
        await _complete(n)
    assert (await _complete(n)).parsed == {"ok": True}
    assert (await _complete(n)).parsed == {"ok": True}  # keeps succeeding
    assert len(n.calls) == 3


async def test_nebius_failing_times_then_exhausted():
    n = FakeNebiusClient.failing(NebiusAPIError(), times=2)
    for _ in range(2):
        with pytest.raises(NebiusAPIError):
            await _complete(n)
    with pytest.raises(FakeScriptExhaustedError, match="FakeNebiusClient"):
        await _complete(n)
    strict = FakeNebiusClient.raise_once_then(NebiusTimeoutError(), {"a": 1}, default_after=False)
    with pytest.raises(NebiusTimeoutError):
        await _complete(strict)
    await _complete(strict)
    with pytest.raises(FakeScriptExhaustedError):
        await _complete(strict)


def test_exhaustion_error_is_not_a_nebius_error():
    # Script exhaustion must surface as a test bug, never be swallowed as an AI failure.
    from contentbu.components.nebius import NebiusError

    assert not issubclass(FakeScriptExhaustedError, NebiusError)
