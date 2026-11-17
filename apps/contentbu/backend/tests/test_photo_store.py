"""Construction tasks 3.1 and 3.2: media columns, migration 0006, the photo store and the photo read route."""
from __future__ import annotations

import subprocess
import sys
from uuid import uuid4

import httpx
import pytest
from photo_support import make_image, temp_construction_business
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from contentbu.api.app import create_app
from contentbu.components import FakeGenerator
from agentbu.testing.fixtures import ALEMBIC_DIR, alembic_env
from contentbu.limits import ContentBuLimits
from agentbu.media.store import DbPhotoStore, build_photo_store
from agentbu.models import Capture, CapturePhoto
from agentbu.repository import CaptureInput, NotFoundError
from agentbu.schemas import CaptureOut

pytestmark = pytest.mark.integration

JPEG = make_image("JPEG", exif=False)


def _photo_input(**kw) -> CaptureInput:
    return CaptureInput(
        content="Owner's note: valve\n\nWhat the photo shows: a copper pipe.",
        media_type="photo",
        owner_note="valve",
        photo_description="a copper pipe.",
        photo_jpeg=JPEG,
        **kw,
    )


def _alembic(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", *args],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=120,
    )
    if check:
        assert proc.returncode == 0, f"alembic {' '.join(args)}:\n{proc.stdout}\n{proc.stderr}"
    return proc


# -- 3.1: columns, schemas, migration ---------------------------------------------------------------------
async def test_a_photo_capture_round_trips_its_media_fields_and_computes_the_photo_url(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        cap = await repo.add_capture(bid, _photo_input())
        out = CaptureOut.model_validate(cap)
        assert (out.media_type, out.owner_note, out.photo_description) == ("photo", "valve", "a copper pipe.")
        assert out.photo_url == f"/businesses/{bid}/captures/{cap.id}/photo"
        assert "data" not in out.model_dump() and "photo_jpeg" not in out.model_dump()  # bytes never in the schema
        text_cap = await repo.add_capture(bid, CaptureInput(content="plain"))
        plain = CaptureOut.model_validate(text_cap)
        assert plain.media_type == "" and plain.photo_url is None


async def test_the_database_rejects_an_unknown_media_type(session_factory):
    async with temp_construction_business(session_factory) as (_repo, session, bid):
        session.add(Capture(business_id=bid, content="x", media_type="video"))
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


async def test_a_photo_capture_needs_bytes_and_a_text_capture_takes_none(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        with pytest.raises(ValueError):
            await repo.add_capture(bid, CaptureInput(content="x", media_type="photo"))
        with pytest.raises(ValueError):
            await repo.add_capture(bid, CaptureInput(content="x", photo_jpeg=JPEG))
        assert await repo.list_captures(bid) == []


async def test_deleting_a_capture_removes_its_photo_row(session_factory):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        cap = await repo.add_capture(bid, _photo_input())
        assert await session.scalar(select(CapturePhoto.capture_id).where(CapturePhoto.capture_id == cap.id))
        await session.execute(text("DELETE FROM captures WHERE id = :i"), {"i": cap.id})
        await session.commit()
        assert await session.scalar(select(CapturePhoto.capture_id).where(CapturePhoto.capture_id == cap.id)) is None


async def test_migration_0006_keeps_existing_captures_and_downgrade_fails_loudly_with_a_photo(session_factory, engine):
    bid, cid = uuid4(), uuid4()
    await engine.dispose()
    _alembic("downgrade", "0005")
    try:
        async with session_factory() as s:
            await s.execute(text("INSERT INTO businesses (id, style_pack) VALUES (:b, 'construction')"), {"b": bid})
            await s.execute(
                text("INSERT INTO captures (id, business_id, source_type, content, classification) "
                     "VALUES (:c, :b, 'manual', 'old note', 'business_relevant')"),
                {"c": cid, "b": bid},
            )
            await s.commit()
        await engine.dispose()
        _alembic("upgrade", "head")
        async with session_factory() as s:
            row = (await s.execute(text(
                "SELECT media_type, owner_note, photo_description FROM captures WHERE id = :c"), {"c": cid})).one()
            assert tuple(row) == ("", "", "")  # an old capture is a text capture
            await s.execute(text("UPDATE captures SET media_type = 'photo' WHERE id = :c"), {"c": cid})
            await s.commit()
        await engine.dispose()
        proc = _alembic("downgrade", "0005", check=False)
        assert proc.returncode != 0 and "photo capture" in proc.stderr + proc.stdout
        async with session_factory() as s:
            await s.execute(text("UPDATE captures SET media_type = '' WHERE id = :c"), {"c": cid})
            await s.commit()
        await engine.dispose()
    finally:
        _alembic("upgrade", "head")
        await engine.dispose()
        async with session_factory() as s:
            await s.execute(text("DELETE FROM businesses WHERE id = :b"), {"b": bid})
            await s.commit()
        await engine.dispose()


# -- 3.2: the store ------------------------------------------------------------------------------------------
async def test_put_and_get_round_trip_in_the_capture_transaction(session_factory):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        cap = await repo.add_capture(bid, _photo_input())
        async with session_factory() as other:  # a different session sees it: it was committed
            assert await DbPhotoStore(other).get(cap.id) == JPEG
        assert await repo.photo_store.get(cap.id) == JPEG


async def test_a_failed_commit_leaves_no_capture_and_no_photo_row(session_factory, monkeypatch):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        async def boom():
            raise RuntimeError("commit failed")

        monkeypatch.setattr(session, "commit", boom)
        with pytest.raises(RuntimeError):
            await repo.add_capture(bid, _photo_input())
        monkeypatch.undo()
        assert await repo.list_captures(bid) == []
        assert await session.scalar(select(CapturePhoto.capture_id)) is None


async def test_a_missing_photo_raises_key_error(session_factory):
    async with session_factory() as s:
        with pytest.raises(KeyError):
            await DbPhotoStore(s).get(uuid4())


def test_an_unknown_store_fails_at_startup(session_factory):
    with pytest.raises(ValueError):
        build_photo_store("bucket", None)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        create_app(session_factory, limits=ContentBuLimits(photo_store="bucket"))


# -- 3.2: the read route ----------------------------------------------------------------------------------------
def _client(session_factory) -> httpx.AsyncClient:
    app = create_app(session_factory, component_factory=_no_components, limits=ContentBuLimits())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def _no_components(repo, business_id, style_pack):  # the photo read route builds none
    raise AssertionError("no Nebius components may be built to read a photo")


async def test_the_photo_route_is_open_serves_the_bytes_and_scopes_by_business(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        async with temp_construction_business(session_factory, name="Stranger") as (_r2, _s2, other):
            photo = await repo.add_capture(bid, _photo_input())
            plain = await repo.add_capture(bid, CaptureInput(content="plain"))
            async with _client(session_factory) as client:
                ok = await client.get(f"/api/businesses/{bid}/captures/{photo.id}/photo")  # no token
                assert ok.status_code == 200 and ok.content == JPEG
                assert ok.headers["content-type"] == "image/jpeg"
                assert ok.headers["x-content-type-options"] == "nosniff"
                assert ok.headers["content-disposition"] == "inline"
                assert "immutable" in ok.headers["cache-control"]
                dl = await client.get(f"/api/businesses/{bid}/captures/{photo.id}/photo?download=1")
                assert dl.headers["content-disposition"] == 'attachment; filename="photo.jpg"'
                # Another business's id for the same capture, a text capture and an unknown id: the same 404.
                for url in (
                    f"/api/businesses/{other}/captures/{photo.id}/photo",
                    f"/api/businesses/{bid}/captures/{plain.id}/photo",
                    f"/api/businesses/{bid}/captures/{uuid4()}/photo",
                ):
                    res = await client.get(url)
                    assert res.status_code == 404 and res.json() == {"detail": "Not found", "code": "not_found"}


async def test_not_found_error_is_what_a_foreign_capture_raises(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        with pytest.raises(NotFoundError):
            await repo.get_capture(bid, uuid4())


_ = FakeGenerator  # imported so the components package is loaded the same way as in the other API tests
