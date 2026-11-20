"""Publishing task 2: "mark as posted" with a public link, the compliance guard, and properties P1 and P2 (server side).

Real test Postgres, fake Nebius components (never called here). Businesses are fictional and deleted at the end.
"""
from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from api_env import Env
from capture_support import bearer
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import select, update

from contentbu.captions import compose_caption
from contentbu.models import ContentPost
from agentbu.repository import CaptureInput
from contentbu.repository import (
    ClaimInput,
    IdeaInput,
    ContentRepository,
    PostInput,
)
from contentbu.schemas import ContentPostOut

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


async def _post(env, *, status="approved", compliant=True, network="x", texts=(), failed=()):
    """A post of business A in the given state (set directly: the transitions are tested elsewhere)."""
    async with env.session_factory() as s:
        repo = ContentRepository(s)
        cap = await repo.add_capture(env.a, CaptureInput(content=f"note {uuid4()}"))
        idea = await repo.add_idea(env.a, IdeaInput(title=f"Idea {uuid4()}", capture_ids=(cap.id,)))
        post = await repo.save_post(
            env.a,
            PostInput(
                idea_id=idea.id,
                post_text=texts[0][1] if texts else "A short post.",
                network=network,
                deterministic_compliant=True,
                texts=tuple(texts),
                claims=(ClaimInput("A short post", cap.id),),
            ),
        )
        await s.execute(
            update(ContentPost)
            .where(ContentPost.id == post.id)
            .values(
                status=status,
                deterministic_compliant=compliant,
                non_compliance_reason=None if compliant else "Too long.",
                failed_checks=[] if compliant else list(failed or [{"check": "length_limit", "reason": "Too long.", "data": {}}]),
            )
        )
        await s.commit()
        return post.id


def _url(env, pid):
    return f"/api/businesses/{env.a}/posts/{pid}/post"


async def _row(env, pid):
    async with env.session_factory() as s:
        return (await s.execute(select(ContentPost.status, ContentPost.posted_at, ContentPost.posted_url).where(ContentPost.id == pid))).one()


# -- examples ----------------------------------------------------------------------------------------------------------


async def test_no_body_works_as_before_and_stamps_the_date(env):
    pid = await _post(env)
    before = dt.datetime.now(dt.UTC)
    async with env.client() as c:
        res = await c.post(_url(env, pid), headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "posted" and body["posted_url"] is None
    assert dt.datetime.fromisoformat(body["posted_at"]) >= before - dt.timedelta(seconds=5)


async def test_a_good_link_is_stored_and_returned(env):
    pid = await _post(env)
    link = "https://x.com/someone/status/1"
    async with env.client() as c:
        res = await c.post(_url(env, pid), json={"url": link}, headers=bearer(env.tokens["pwa"]))
        again = await c.get(f"/api/businesses/{env.a}/posts/{pid}")
        listed = await c.get(f"/api/businesses/{env.a}/posts", params={"status": "posted"})
    assert res.status_code == 200 and res.json()["posted_url"] == link
    assert again.json()["posted_url"] == link and again.json()["posted_at"]
    assert pid and str(pid) in {p["id"] for p in listed.json()}
    status, posted_at, url = await _row(env, pid)
    assert (status, url) == ("posted", link) and posted_at is not None


@pytest.mark.parametrize("blank", ["", "   ", None])
async def test_a_blank_link_means_no_link(env, blank):
    pid = await _post(env)
    async with env.client() as c:
        res = await c.post(_url(env, pid), json={"url": blank}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 200 and res.json()["posted_url"] is None


@pytest.mark.parametrize(
    "link",
    [
        "http://x.com/a",
        "https://evilx.com/a",
        "https://x.com@evil.com/a",
        "https://evil.com\\@x.com/a",
        "https://www.linkedin.com/posts/a",  # a real domain of another network of the same pack
        "javascript:alert(1)",
        "https://x.com/" + "a" * 3000,
    ],
)
async def test_a_bad_link_is_refused_and_nothing_changes(env, link):
    pid = await _post(env)
    async with env.client() as c:
        res = await c.post(_url(env, pid), json={"url": link}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 422 and res.json()["code"] == "validation"
    assert link not in res.text  # the value is never echoed
    status, posted_at, url = await _row(env, pid)
    assert (status, posted_at, url) == ("approved", None, None)


async def test_a_link_of_another_network_of_the_pack_is_refused(env):
    pid = await _post(env, network="linkedin")
    async with env.client() as c:
        res = await c.post(_url(env, pid), json={"url": "https://x.com/a"}, headers=bearer(env.tokens["pwa"]))
        ok = await c.post(_url(env, pid), json={"url": "https://www.linkedin.com/posts/a"}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 422 and ok.status_code == 200


async def test_an_unknown_field_is_refused(env):
    pid = await _post(env)
    async with env.client() as c:
        res = await c.post(_url(env, pid), json={"url": None, "status": "approved"}, headers=bearer(env.tokens["pwa"]))
    assert res.status_code == 422


async def test_a_second_call_is_a_conflict_and_keeps_the_first_link(env):
    pid = await _post(env)
    async with env.client() as c:
        first = await c.post(_url(env, pid), json={"url": "https://x.com/a"}, headers=bearer(env.tokens["pwa"]))
        second = await c.post(_url(env, pid), json={"url": "https://x.com/b"}, headers=bearer(env.tokens["pwa"]))
    assert first.status_code == 200 and second.status_code == 409
    assert (await _row(env, pid)).posted_url == "https://x.com/a"


async def test_another_business_or_no_token_is_refused(env):
    pid = await _post(env)
    async with env.client() as c:
        none = await c.post(_url(env, pid), json={"url": "https://x.com/a"})
        stranger = await c.post(_url(env, pid), json={"url": "https://x.com/a"}, headers=bearer(env.b_pwa))
    assert none.status_code == 401 and stranger.status_code == 404
    assert (await _row(env, pid)).status == "approved"


# -- P1 (server side) ---------------------------------------------------------------------------------------------------
# Feature: publishing, Property P1: only approved posts publish. The domain is finite, so it is checked in full.


@pytest.mark.parametrize("status", ["draft", "approved", "posted"])
@pytest.mark.parametrize("compliant", [True, False])
async def test_p1_mark_posted_succeeds_exactly_for_approved_and_compliant(env, status, compliant):
    pid = await _post(env, status=status, compliant=compliant)
    async with env.client() as c:
        res = await c.post(_url(env, pid), headers=bearer(env.tokens["pwa"]))
    row = await _row(env, pid)
    if status == "approved" and compliant:
        assert res.status_code == 200 and row.status == "posted" and row.posted_at is not None
    else:
        assert res.status_code == 409 and res.json()["code"] == "conflict"
        assert (row.status, row.posted_at, row.posted_url) == (status, None, None)
        if status == "approved":  # the failed check is explained in plain words
            assert "Too long." in res.json()["detail"]


# -- P2 (server side) ---------------------------------------------------------------------------------------------------
# Feature: publishing, Property P2: the Caption is the Caption checked.

_texts = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), min_size=1, max_size=80)
_order = st.permutations(["en", "es"]).map(tuple)


def _out(texts: dict[str, str]) -> ContentPostOut:
    now = dt.datetime.now(dt.UTC)
    return ContentPostOut(
        id=uuid4(), business_id=uuid4(), idea_id=uuid4(), post_text=next(iter(texts.values())), texts=texts,
        network="x", status="approved", deterministic_compliant=True, created_at=now, updated_at=now,
    )


@given(en=_texts, es=_texts, order=_order, subset=st.booleans())
def test_p2_the_api_caption_is_the_composed_caption(en, es, order, subset):
    languages = order[:1] if subset else order
    by_language = {"en": en, "es": es}
    texts = {lang: by_language[lang] for lang in languages}
    assert _out(texts).caption == compose_caption(texts, languages)


async def test_p2_the_caption_the_api_serves_follows_the_stored_language_order(env):
    pid = await _post(env, texts=(("es", "Hola mundo."), ("en", "Hello world.")))
    async with env.client() as c:
        body = (await c.get(f"/api/businesses/{env.a}/posts/{pid}")).json()
    assert list(body["texts"]) == ["es", "en"]
    assert body["caption"] == "Hola mundo.\n\nHello world."
    assert body["caption"] == compose_caption({"es": "Hola mundo.", "en": "Hello world."}, ("es", "en"))
