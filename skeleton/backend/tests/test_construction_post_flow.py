"""Construction spec, backend: texts per language through generation, edit and the API, the app setup
endpoint, profile validation on ``PUT``, K2 with the database, and migration ``0004``.

Fakes only, real test Postgres, no network. The business is fictional (``Test Contractor``, license
``0000000``) and created at run time.
"""

from __future__ import annotations

import subprocess
import sys
from uuid import uuid4

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import delete, text

from contentbu.api.app import create_app
from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.components.nebius import NebiusParseError
from contentbu.config import BACKEND_DIR
from contentbu.limits import AppLimits
from contentbu.models import Business, ContentPost
from contentbu.repository import (
    BusinessProfileInput,
    CaptureInput,
    IdeaInput,
    MemoryRepository,
)
from contentbu.schemas import RawPost
from contentbu.services import (
    EditDeps,
    GenerationDeps,
    InvalidTransitionError,
    UnknownLanguageError,
    approve_post,
    edit_post,
    generate_content,
)
from contentbu.style.loader import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("construction")
PS_PACK = load_style_pack("professional-services")
LINE = "CSLB Lic. #0000000"
EN = f"Replace the old valve before it fails.\n{LINE}"
ES = f"Cambie la válvula vieja antes de que falle.\n{LINE}"
RULE_DATA = {"license_number": "0000000", "license_state": "CA"}


async def _wipe(session_factory, business_id):
    async with session_factory() as s:
        await s.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
        await s.execute(delete(Business).where(Business.id == business_id))
        await s.commit()


@pytest.fixture
async def env(session_factory):
    """A fictional contractor, one capture and one idea. Yields (repo, business_id, capture_id, idea_id)."""
    async with session_factory() as session:
        repo = MemoryRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "construction",
            BusinessProfileInput(
                name=f"Test Contractor {uuid4().hex[:8]}",
                rule_data=RULE_DATA,
                owner_language="es",
                topics=("repairs",),
                audience=("homeowners",),
            ),
        )
        cap = await repo.add_capture(business.id, CaptureInput(content="A fictional note about a valve."))
        idea = await repo.add_idea(business.id, IdeaInput(title="Valves", capture_ids=(cap.id,)))
        yield repo, business.id, cap.id, idea.id
    await _wipe(session_factory, business.id)


def _generator(cap_id, en=EN, es=ES):
    return FakeGenerator.with_sources("", [cap_id], texts={"en": en, "es": es})


async def _generate(repo, bid, idea_id, generator, network="instagram", pack=PACK):
    return await generate_content(
        GenerationDeps(repo, generator, FakeLLMReviewer(), pack), bid, idea_id, network
    )


# -- 2.6: texts through generation ----------------------------------------------------------------


async def test_a_two_language_post_is_stored_in_pack_order(env):
    repo, bid, cap_id, idea_id = env
    result = await _generate(repo, bid, idea_id, _generator(cap_id, en=EN, es=ES))
    post = result.post
    assert list(post.texts) == ["en", "es"]
    assert post.texts == {"en": EN, "es": ES}
    assert post.post_text == EN  # always the first language
    assert post.caption == f"{EN}\n\n{ES}"
    assert post.deterministic_compliant, post.non_compliance_reason
    stored = await repo.get_post(bid, post.id)
    assert [t["language"] for t in stored.texts] == ["en", "es"]


async def test_the_model_may_answer_in_either_order_the_pack_order_wins(env):
    repo, bid, cap_id, idea_id = env
    raw = RawPost(texts={"es": ES, "en": EN}, claims=[])
    result = await _generate(repo, bid, idea_id, FakeGenerator(default=raw))
    assert list(result.post.texts) == ["en", "es"]


@pytest.mark.parametrize("texts", [{"en": EN}, {"en": EN, "es": "  "}, {}])
async def test_a_missing_language_is_an_unusable_answer_and_stores_nothing(env, texts):
    repo, bid, _cap_id, idea_id = env
    with pytest.raises(NebiusParseError):
        await _generate(repo, bid, idea_id, FakeGenerator(default=RawPost(texts=texts, claims=[])))
    assert (await repo.get_idea(bid, idea_id)).status == "new"
    assert await repo.list_posts(bid) == []


async def test_a_missing_license_line_in_one_language_blocks_approval(env):
    repo, bid, cap_id, idea_id = env
    result = await _generate(repo, bid, idea_id, _generator(cap_id, es="Cambie la válvula vieja."))
    post = result.post
    assert not post.deterministic_compliant
    failure = next(f for f in post.failed_checks if f.check == "required_lines")
    assert failure.data["missing"] == [{"language": "es", "line": LINE}]
    with pytest.raises(InvalidTransitionError):
        await approve_post(repo, bid, post.id)


async def test_invalid_rule_data_blocks_the_post_and_names_the_field_not_the_value(env):
    repo, bid, cap_id, idea_id = env
    await repo.update_profile(
        bid, BusinessProfileInput(name="Test Contractor X", rule_data={"license_number": "0000000", "license_state": "NY"})
    )
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    failure = next(f for f in post.failed_checks if f.check == "required_lines")
    assert failure.data["rule_data_error"] == "license_state"
    assert "0000000" not in failure.reason and "NY" not in failure.reason


async def test_the_caption_length_counts_both_languages(env):
    repo, bid, cap_id, idea_id = env
    long_en = "a" * 1200 + f"\n{LINE}"
    long_es = "b" * 1200 + f"\n{LINE}"
    post = (await _generate(repo, bid, idea_id, _generator(cap_id, en=long_en, es=long_es))).post
    failure = next(f for f in post.failed_checks if f.check == "length_limit")
    assert failure.data["parts"] == {"en": len(long_en), "es": len(long_es)}
    assert failure.data["length"] == len(long_en) + len(long_es) + 2 and failure.data["max_length"] == 2200


# -- 2.6: editing -----------------------------------------------------------------------------------


async def test_editing_spanish_keeps_english_and_records_a_spanish_edit(env):
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    new_es = f"Cambie la válvula pronto.\n{LINE}"
    out = await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"es": new_es})
    assert out.texts == {"en": EN, "es": new_es}
    assert out.post_text == EN and out.deterministic_compliant
    edits = await repo.list_owner_edits(bid, post.id)
    assert [(e.language, e.previous_text, e.new_text) for e in edits] == [("es", ES, new_es)]


async def test_editing_both_languages_records_two_edits(env):
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    en2, es2 = f"New English.\n{LINE}", f"Nuevo español.\n{LINE}"
    await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"en": en2, "es": es2})
    edits = await repo.list_owner_edits(bid, post.id)
    assert sorted((e.language, e.new_text) for e in edits) == [("en", en2), ("es", es2)]
    assert (await repo.get_post(bid, post.id)).post_text == en2


async def test_an_edit_that_changes_nothing_is_a_no_op(env):
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"en": EN, "es": ES})
    assert await repo.list_owner_edits(bid, post.id) == []


async def test_an_unknown_or_blank_edit_is_refused(env):
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    deps = EditDeps(repo, FakeLLMReviewer(), PACK)
    with pytest.raises(UnknownLanguageError):
        await edit_post(deps, bid, post.id, {"fr": "Bonjour"})
    with pytest.raises(ValueError):
        await edit_post(deps, bid, post.id, {"es": "   "})


async def test_the_next_generation_receives_the_edits_per_language(env):
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    new_es = f"Cambie la válvula pronto.\n{LINE}"
    await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"es": new_es})
    idea2 = await repo.add_idea(bid, IdeaInput(title="Pipes", capture_ids=(cap_id,)))
    gen = _generator(cap_id)
    await _generate(repo, bid, idea2.id, gen)
    received = gen.calls[0].memory.owner_edits
    assert [(e.language, e.previous_text, e.new_text) for e in received] == [("es", ES, new_es)]


async def test_removing_the_line_in_an_edit_re_blocks_the_post(env):
    """K2, database part: an edit that removes the line makes the post non-compliant again."""
    repo, bid, cap_id, idea_id = env
    post = (await _generate(repo, bid, idea_id, _generator(cap_id))).post
    deps = EditDeps(repo, FakeLLMReviewer(), PACK)
    approved = await approve_post(repo, bid, post.id)
    assert approved.status == "approved"
    out = await edit_post(deps, bid, post.id, {"en": "Replace the old valve before it fails."})
    assert out.status == "draft" and not out.deterministic_compliant
    with pytest.raises(InvalidTransitionError):
        await approve_post(repo, bid, post.id)
    fixed = await edit_post(deps, bid, post.id, {"en": EN})
    assert fixed.deterministic_compliant


# Feature: construction, Property K2: License line
# **Validates: Requirements 8.2, 8.4, 11.2**
@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(en_has=st.booleans(), es_has=st.booleans())
async def test_k2_approve_post_refuses_every_post_missing_the_line(env, en_has, es_has):
    repo, bid, cap_id, idea_id = env
    idea = await repo.add_idea(bid, IdeaInput(title=f"K2 {uuid4().hex[:6]}", capture_ids=(cap_id,)))
    en = EN if en_has else "Replace the old valve."
    es = ES if es_has else "Cambie la válvula vieja."
    post = (await _generate(repo, bid, idea.id, _generator(cap_id, en=en, es=es))).post
    assert post.deterministic_compliant == (en_has and es_has)
    if en_has and es_has:
        assert (await approve_post(repo, bid, post.id)).status == "approved"
    else:
        with pytest.raises(InvalidTransitionError):
            await approve_post(repo, bid, post.id)
        assert (await repo.get_post(bid, post.id)).status == "draft"


# -- one language: exactly as before ----------------------------------------------------------------


async def test_a_one_language_pack_behaves_exactly_as_before(session_factory):
    async with session_factory() as session:
        repo = MemoryRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name=f"One Language Co {uuid4().hex[:8]}")
        )
        bid = business.id
        try:
            cap = await repo.add_capture(business.id, CaptureInput(content="Due on 15"))
            idea = await repo.add_idea(business.id, IdeaInput(title="Taxes", capture_ids=(cap.id,)))
            gen = FakeGenerator.with_sources("Taxes are due on 15.", [cap.id])
            post = (await _generate(repo, business.id, idea.id, gen, network="x", pack=PS_PACK)).post
            assert post.texts == {"en": "Taxes are due on 15."} and post.caption == post.post_text
            assert [t["language"] for t in (await repo.get_post(business.id, post.id)).texts] == ["en"]
            out = await edit_post(EditDeps(repo, FakeLLMReviewer(), PS_PACK), business.id, post.id, "Due on 15 April.")
            assert out.post_text == "Due on 15 April." and out.texts == {"en": "Due on 15 April."}
            edits = await repo.list_owner_edits(business.id, post.id)
            assert [(e.language, e.new_text) for e in edits] == [("en", "Due on 15 April.")]
        finally:
            await session.rollback()
            await _wipe(session_factory, bid)


# -- the API: app setup, profile validation, error codes ---------------------------------------------


async def test_app_setup_endpoint_for_both_industries(session_factory, env):
    repo, bid, _cap, _idea = env
    app = create_app(session_factory, component_factory=FakeComponents().factory, limits=AppLimits())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        res = await client.get(f"/api/businesses/{bid}/app")
        assert res.status_code == 200
        assert res.json() == {
            "industry": "construction",
            "capture_inputs": ["photo", "text"],
            "languages": ["en", "es"],
            "owner_language": "es",
            "networks": [
                {"slug": "instagram", "display_name": "Instagram", "max_length": 2200},
                {"slug": "facebook", "display_name": "Facebook", "max_length": 63206},
            ],
        }
        assert "Test Contractor" not in res.text and "0000000" not in res.text  # no profile content
        missing = await client.get(f"/api/businesses/{uuid4()}/app")
        assert missing.status_code == 404 and missing.json()["code"] == "not_found"


async def test_app_setup_for_professional_services_lists_only_text(session_factory):
    async with session_factory() as session:
        business, _, _ = await MemoryRepository(session).upsert_business_profile(
            "professional-services", BusinessProfileInput(name=f"PS Setup Co {uuid4().hex[:8]}")
        )
    bid = business.id
    try:
        app = create_app(session_factory, component_factory=FakeComponents().factory, limits=AppLimits())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            body = (await client.get(f"/api/businesses/{bid}/app")).json()
        assert body["industry"] == "professional-services"
        assert body["capture_inputs"] == ["text"] and body["languages"] == ["en"] and body["owner_language"] == "en"
    finally:
        await _wipe(session_factory, bid)


async def test_put_profile_refuses_todo_markers_and_bad_rule_data_without_echoing_values(session_factory, env):
    repo, bid, _cap, _idea = env
    token = await issue_token(session_factory, bid)
    app = create_app(session_factory, component_factory=FakeComponents().factory, limits=AppLimits())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
    ) as client:
        url = f"/api/businesses/{bid}/profile"
        todo = await client.put(url, json={"name": "Test Contractor", "voice_samples": ["TODO(owner): your posts"], "rule_data": RULE_DATA})
        assert todo.status_code == 422 and todo.json()["code"] == "validation"
        assert "TODO(owner)" not in todo.text and "your posts" not in todo.text
        assert todo.json()["detail"][0]["loc"][-2:] == ["voice_samples", "0"]
        unknown = await client.put(url, json={"name": "Test Contractor", "rule_data": {**RULE_DATA, "licence": "9999999"}})
        assert unknown.status_code == 422 and "9999999" not in unknown.text
        bad = await client.put(url, json={"name": "Test Contractor", "rule_data": {"license_number": "ABC12", "license_state": "CA"}})
        assert bad.status_code == 422 and "ABC12" not in bad.text
        ok = await client.put(url, json={"name": "Test Contractor", "owner_language": "en", "rule_data": RULE_DATA})
        assert ok.status_code == 200
        assert ok.json()["rule_data"] == RULE_DATA and ok.json()["owner_language"] == "en"
        bad_lang = await client.put(url, json={"name": "Test Contractor", "owner_language": "fr", "rule_data": RULE_DATA})
        assert bad_lang.status_code == 422


async def test_generate_edit_and_error_codes_through_the_api(session_factory, env):
    repo, bid, cap_id, idea_id = env
    token = await issue_token(session_factory, bid)
    fakes = FakeComponents(generator=_generator(cap_id))
    app = create_app(session_factory, component_factory=fakes.factory, limits=AppLimits())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
    ) as client:
        gen = await client.post(f"/api/businesses/{bid}/ideas/{idea_id}/generate", json={"network": "instagram"})
        assert gen.status_code == 200, gen.text
        post = gen.json()
        assert post["texts"] == {"en": EN, "es": ES} and post["caption"] == f"{EN}\n\n{ES}"
        url = f"/api/businesses/{bid}/posts/{post['id']}"
        new_es = f"Cambie la válvula pronto.\n{LINE}"
        edited = await client.put(url, json={"texts": {"es": new_es}})
        assert edited.status_code == 200 and edited.json()["texts"] == {"en": EN, "es": new_es}
        both = await client.put(url, json={"post_text": "x", "texts": {"es": "y"}})
        assert both.status_code == 422 and both.json()["code"] == "validation"
        neither = await client.put(url, json={})
        assert neither.status_code == 422
        unknown_lang = await client.put(url, json={"texts": {"fr": "Bonjour"}})
        assert unknown_lang.status_code == 422 and unknown_lang.json()["code"] == "validation"
        again = await client.post(f"/api/businesses/{bid}/ideas/{idea_id}/generate", json={"network": "instagram"})
        assert again.status_code == 409 and again.json()["code"] == "conflict"
        approve_blocked = await client.post(f"{url}/approve")
        assert approve_blocked.status_code == 200  # compliant: both lines present
        assert (await client.post(f"/api/businesses/{uuid4()}/ideas/{idea_id}/reject")).json()["code"] in {"not_found", "forbidden", "unauthorized"}


async def test_dropped_claims_carry_a_stable_code(session_factory, env):
    repo, bid, cap_id, idea_id = env
    token = await issue_token(session_factory, bid)
    raw = RawPost(texts={"en": EN, "es": ES}, claims=[])
    from contentbu.schemas import RawClaim

    raw.claims = [RawClaim(text="x", source_capture_id=str(uuid4()))]
    fakes = FakeComponents(generator=FakeGenerator(default=raw))
    app = create_app(session_factory, component_factory=fakes.factory, limits=AppLimits())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
    ) as client:
        res = await client.post(f"/api/businesses/{bid}/ideas/{idea_id}/generate", json={"network": "facebook"})
    assert res.status_code == 200
    assert [d["code"] for d in res.json()["dropped_claims"]] == ["unresolved_source"]


# -- migration 0004 --------------------------------------------------------------------------------------


def _alembic(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", *args],
        cwd=BACKEND_DIR, capture_output=True, text=True, timeout=120,
    )
    if check:
        assert proc.returncode == 0, f"alembic {' '.join(args)}:\n{proc.stdout}\n{proc.stderr}"
    return proc


async def test_migration_0004_keeps_existing_rows_valid_and_downgrade_fails_loudly(session_factory, engine):
    bid, cid, iid, pid = uuid4(), uuid4(), uuid4(), uuid4()
    await engine.dispose()  # release pooled connections: alembic downgrades under them
    _alembic("downgrade", "0003")
    try:
        async with session_factory() as s:
            await s.execute(text("INSERT INTO businesses (id, style_pack) VALUES (:b, 'professional-services')"), {"b": bid})
            await s.execute(
                text(
                    "INSERT INTO business_profiles (id, business_id, name, audience, topics, trusted_sources, "
                    "voice_samples, hard_rules) VALUES (:i, :b, 'Old Co', '[]', '[]', '[]', '[]', '[]')"
                ),
                {"i": uuid4(), "b": bid},
            )
            await s.execute(
                text("INSERT INTO captures (id, business_id, source_type, content, classification) VALUES (:c, :b, 'manual', 'note', 'business_relevant')"),
                {"c": cid, "b": bid},
            )
            await s.execute(text("INSERT INTO ideas (id, business_id, title) VALUES (:i, :b, 'Idea')"), {"i": iid, "b": bid})
            await s.execute(
                text(
                    "INSERT INTO content_posts (id, business_id, idea_id, post_text, network, deterministic_compliant) "
                    "VALUES (:p, :b, :i, 'Old post.', 'x', true)"
                ),
                {"p": pid, "b": bid, "i": iid},
            )
            await s.execute(
                text("INSERT INTO owner_edits (id, business_id, content_post_id, previous_text, new_text) VALUES (:e, :b, :p, 'a', 'b')"),
                {"e": uuid4(), "b": bid, "p": pid},
            )
            await s.commit()
        await engine.dispose()
        _alembic("upgrade", "head")
        async with session_factory() as s:
            profile = (await s.execute(text("SELECT rule_data, owner_language FROM business_profiles WHERE business_id = :b"), {"b": bid})).one()
            assert tuple(profile) == ({}, "en")
            post = (await s.execute(text("SELECT post_text, texts FROM content_posts WHERE id = :p"), {"p": pid})).one()
            assert post.texts == [{"language": "en", "text": "Old post."}] and post.post_text == "Old post."
            assert await s.scalar(text("SELECT language FROM owner_edits WHERE business_id = :b"), {"b": bid}) == "en"
            # The new CHECK is live.
            with pytest.raises(Exception):  # noqa: B017 - IntegrityError from the driver
                await s.execute(text("UPDATE business_profiles SET owner_language = 'English' WHERE business_id = :b"), {"b": bid})
            await s.rollback()
            # A post with two texts makes the downgrade fail loudly, and the schema stays at head.
            await s.execute(
                text("UPDATE content_posts SET texts = '[{\"language\":\"en\",\"text\":\"a\"},{\"language\":\"es\",\"text\":\"b\"}]' WHERE id = :p"),
                {"p": pid},
            )
            await s.commit()
        await engine.dispose()
        proc = _alembic("downgrade", "0003", check=False)
        assert proc.returncode != 0 and "more than one language" in proc.stderr + proc.stdout
        async with session_factory() as s:
            assert await s.scalar(text("SELECT count(*) FROM information_schema.columns WHERE table_name = 'content_posts' AND column_name = 'texts'")) == 1
            await s.execute(text("UPDATE content_posts SET texts = '[{\"language\":\"en\",\"text\":\"a\"}]' WHERE id = :p"), {"p": pid})
            await s.commit()
        await engine.dispose()
    finally:
        _alembic("upgrade", "head")
        await engine.dispose()
        async with session_factory() as s:
            await s.execute(text("DELETE FROM businesses WHERE id = :b"), {"b": bid})
            await s.commit()
        await engine.dispose()
