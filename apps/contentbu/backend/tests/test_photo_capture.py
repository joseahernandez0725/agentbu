"""Construction task 3.5: the photo capture service and route (fakes, real test Postgres, no network).

The business is fictional and created at run time.
"""
from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token
from photo_support import make_image, temp_construction_business
from sqlalchemy import func, select

from contentbu.api.app import create_app
from contentbu.components import Classification, FakeClassifier, FakeIdeaGenerator, FakePhotoDescriber
from agentbu.components.nebius import NebiusAPIError
from contentbu.limits import ContentBuLimits
from agentbu.models import CapturePhoto, RateEvent
from contentbu.services.capture import CaptureDeps
from contentbu.services.photo_capture import (
    NoteTooLongError,
    PhotoCaptureDeps,
    PhotoNeedsNoteError,
    PhotoNotAcceptedError,
    compose_photo_content,
    submit_photo_capture,
)
from agentbu.media.images import InvalidPhotoError
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("construction")
PS_PACK = load_style_pack("professional-services")
PHOTO = make_image("JPEG", size=(80, 60))
NOTE = "Replaced the shutoff valve under the sink"


def _deps(repo, *, classifier=None, describer=None, pack=PACK, ideas=None, max_note_chars=2000):
    return PhotoCaptureDeps(
        capture=CaptureDeps(
            repo,
            classifier or FakeClassifier(default=Classification.BUSINESS_RELEVANT),
            ideas or FakeIdeaGenerator(),
        ),
        describer=describer or FakePhotoDescriber(),
        style_pack=pack,
        max_note_chars=max_note_chars,
    )


async def _photo_rows(session) -> int:
    return await session.scalar(select(func.count()).select_from(CapturePhoto))


# -- the service ---------------------------------------------------------------------------------------------
async def test_a_kept_photo_stores_the_photo_row_the_capture_and_an_idea(session_factory):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        ideas = FakeIdeaGenerator()
        result = await submit_photo_capture(_deps(repo, ideas=ideas), bid, PHOTO, NOTE)
        assert result.idea is not None
        (cap,) = await repo.list_captures(bid)
        assert cap.media_type == "photo" and cap.owner_note == NOTE
        assert cap.photo_description == "A copper pipe with a new valve under a kitchen sink."
        assert cap.content == compose_photo_content(NOTE, cap.photo_description)
        stored = await repo.photo_store.get(cap.id)
        assert stored[:3] == b"\xff\xd8\xff" and b"Exif" not in stored and stored != PHOTO  # sanitized, not the upload
        assert [c.id for c in result.idea.captures] == [cap.id]


async def test_the_idea_is_drafted_with_kind_photo(session_factory):
    ideas = FakeIdeaGenerator()
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        await submit_photo_capture(_deps(repo, ideas=ideas), bid, PHOTO, NOTE)
    assert ideas.requests == [("photo", ())]


async def test_a_personal_photo_stores_nothing_and_counts(session_factory):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        before = await _photo_rows(session)
        result = await submit_photo_capture(
            _deps(repo, classifier=FakeClassifier(default=Classification.PERSONAL)), bid, PHOTO, NOTE
        )
        assert result.idea is None and result.discarded_count == 1 and result.override_available
        assert NOTE not in result.model_dump_json()
        assert await repo.list_captures(bid) == [] and await _photo_rows(session) == before


async def test_the_override_skips_classification_and_describes_again(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        classifier = FakeClassifier(default=Classification.PERSONAL)
        describer = FakePhotoDescriber()
        deps = _deps(repo, classifier=classifier, describer=describer)
        await submit_photo_capture(deps, bid, PHOTO, NOTE)
        result = await submit_photo_capture(deps, bid, PHOTO, NOTE, owner_override=True)
        assert result.idea is not None
        assert classifier.call_count == 1  # only the first submission was classified
        assert describer.call_count == 2  # the first description was never stored, so it is made again
        assert await repo.get_discarded_count(bid) == 1  # the discard stays counted once


async def test_a_pack_without_photos_is_refused_before_any_work(session_factory):
    async with temp_construction_business(session_factory, pack="professional-services") as (repo, _s, bid):
        describer = FakePhotoDescriber()
        with pytest.raises(PhotoNotAcceptedError):
            await submit_photo_capture(_deps(repo, describer=describer, pack=PS_PACK), bid, b"not even a photo", NOTE)
        assert describer.call_count == 0 and await repo.list_captures(bid) == []


async def test_a_long_note_and_an_invalid_photo_are_refused_before_nebius(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        describer = FakePhotoDescriber()
        with pytest.raises(NoteTooLongError):
            await submit_photo_capture(_deps(repo, describer=describer, max_note_chars=5), bid, PHOTO, "too long")
        with pytest.raises(InvalidPhotoError):
            await submit_photo_capture(_deps(repo, describer=describer), bid, b"\x00" * 100, NOTE)
        assert describer.call_count == 0 and await repo.list_captures(bid) == []


async def test_nothing_usable_and_no_note_needs_a_note(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        describer = FakePhotoDescriber(default="It is in Hayward.")  # every sentence violates
        with pytest.raises(PhotoNeedsNoteError):
            await submit_photo_capture(_deps(repo, describer=describer), bid, PHOTO, "")
        assert describer.call_count == 2 and await repo.list_captures(bid) == []
        # With a note the capture is kept on the note alone.
        result = await submit_photo_capture(_deps(repo, describer=describer), bid, PHOTO, NOTE)
        (cap,) = await repo.list_captures(bid)
        assert result.idea is not None and cap.photo_description == "" and cap.content == f"Owner's note: {NOTE}"


async def test_a_vision_error_stores_nothing(session_factory):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        before = await _photo_rows(session)
        with pytest.raises(NebiusAPIError):
            await submit_photo_capture(
                _deps(repo, describer=FakePhotoDescriber(default=NebiusAPIError())), bid, PHOTO, NOTE
            )
        assert await repo.list_captures(bid) == [] and await _photo_rows(session) == before


# -- the route --------------------------------------------------------------------------------------------------
class _Api:
    def __init__(self, session_factory, fakes: FakeComponents, limits: ContentBuLimits | None = None) -> None:
        self.fakes = fakes
        self.app = create_app(session_factory, component_factory=fakes.factory, limits=limits or ContentBuLimits())

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://t")


def _upload(photo=PHOTO, note=NOTE, override=None):
    data = {"note": note}
    if override is not None:
        data["owner_override"] = override
    return {"data": data, "files": {"photo": ("IMG_0001.HEIC", photo, "image/heic")}}


async def _rate_events(session_factory) -> int:
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(RateEvent))


async def test_route_a_kept_photo_answers_201_with_the_idea_and_its_photo_url(session_factory):
    fakes = FakeComponents()
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with _Api(session_factory, fakes).client() as client:
            res = await client.post(f"/api/businesses/{bid}/captures/photo", headers=bearer(token), **_upload())
            assert res.status_code == 201, res.text
            (cap,) = res.json()["idea"]["captures"]
            assert cap["media_type"] == "photo" and cap["owner_note"] == NOTE
            assert "IMG_0001" not in res.text  # the client's file name is never stored or echoed
            photo = await client.get(f"/api/businesses/{bid}{cap['photo_url'].removeprefix(f'/businesses/{bid}')}")
            assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"


async def test_route_a_personal_photo_stores_nothing_and_can_be_overridden(session_factory):
    fakes = FakeComponents(classification=Classification.PERSONAL)
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with _Api(session_factory, fakes).client() as client:
            url = f"/api/businesses/{bid}/captures/photo"
            res = await client.post(url, headers=bearer(token), **_upload())
            assert res.status_code == 200 and res.json() == {"discarded_count": 1, "override_available": True}
            assert await repo.list_captures(bid) == []
            again = await client.post(url, headers=bearer(token), **_upload(override="true"))
            assert again.status_code == 201 and fakes.classifier.call_count == 1
            assert fakes.describer.call_count == 2


async def test_route_a_non_photo_pack_answers_422_photo_not_accepted(session_factory):
    fakes = FakeComponents()
    async with temp_construction_business(session_factory, pack="professional-services") as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with _Api(session_factory, fakes).client() as client:
            res = await client.post(f"/api/businesses/{bid}/captures/photo", headers=bearer(token), **_upload())
        assert res.status_code == 422 and res.json()["code"] == "photo_not_accepted"
        assert fakes.nebius_calls == 0 and await repo.list_captures(bid) == []


async def test_route_oversize_answers_413_before_authentication(session_factory):
    fakes = FakeComponents()
    limits = ContentBuLimits(photo_max_bytes=1000)
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        async with _Api(session_factory, fakes, limits).client() as client:
            url = f"/api/businesses/{bid}/captures/photo"
            big = b"x" * (200 * 1024)
            # No token at all: still 413, because the size is checked first.
            res = await client.post(url, **_upload(photo=big))
            assert res.status_code == 413 and res.json()["code"] == "photo_too_large"

            # A chunked body (no Content-Length) is counted too.
            async def chunks():
                for _ in range(10):
                    yield b"y" * (20 * 1024)

            chunked = await client.post(url, content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=x"})
            assert chunked.status_code == 413
            # Within the outer cap but above PHOTO_MAX_BYTES: the handler's own guard answers 413.
            token = await issue_token(session_factory, bid)
            inner = await client.post(url, headers=bearer(token), **_upload(photo=b"z" * 5000))
            assert inner.status_code == 413 and inner.json()["code"] == "photo_too_large"
        assert fakes.nebius_calls == 0 and await repo.list_captures(bid) == []


async def test_route_error_codes_for_invalid_photo_long_note_and_needs_note(session_factory):
    fakes = FakeComponents()
    fakes.describer = FakePhotoDescriber(default="It is in Hayward.")
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with _Api(session_factory, fakes).client() as client:
            url = f"/api/businesses/{bid}/captures/photo"
            invalid = await client.post(url, headers=bearer(token), **_upload(photo=b"<html>"))
            assert invalid.status_code == 422 and invalid.json()["code"] == "photo_invalid"
            long = await client.post(url, headers=bearer(token), **_upload(note="n" * 2001))
            assert long.status_code == 422 and long.json()["code"] == "note_too_long"
            assert "nnnn" not in long.text
            needs = await client.post(url, headers=bearer(token), **_upload(note=""))
            assert needs.status_code == 422 and needs.json()["code"] == "photo_needs_note"
        assert await repo.list_captures(bid) == []


async def test_route_a_vision_error_stores_nothing_and_spends_a_rate_slot(session_factory):
    fakes = FakeComponents()
    fakes.describer = FakePhotoDescriber(default=NebiusAPIError())
    async with temp_construction_business(session_factory) as (repo, session, bid):
        token = await issue_token(session_factory, bid)
        before = await _rate_events(session_factory)
        async with _Api(session_factory, fakes).client() as client:
            res = await client.post(f"/api/businesses/{bid}/captures/photo", headers=bearer(token), **_upload())
        assert res.status_code == 502 and res.json()["code"] == "ai_unavailable"
        assert NOTE not in res.text
        assert await repo.list_captures(bid) == [] and await _rate_events(session_factory) == before + 1


async def test_route_the_rate_limit_applies_to_photos(session_factory):
    fakes = FakeComponents()
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        token = await issue_token(session_factory, bid)
        async with _Api(session_factory, fakes, ContentBuLimits(captures_per_hour=1)).client() as client:
            url = f"/api/businesses/{bid}/captures/photo"
            assert (await client.post(url, headers=bearer(token), **_upload())).status_code == 201
            calls = fakes.nebius_calls
            res = await client.post(url, headers=bearer(token), **_upload())
            assert res.status_code == 429 and res.json()["code"] == "rate_limited"
            assert fakes.nebius_calls == calls


async def test_route_another_business_token_is_404_and_no_token_is_401(session_factory):
    fakes = FakeComponents()
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        async with temp_construction_business(session_factory, name="Other") as (_r, _s2, other):
            other_token = await issue_token(session_factory, other)
            async with _Api(session_factory, fakes).client() as client:
                url = f"/api/businesses/{bid}/captures/photo"
                assert (await client.post(url, **_upload())).status_code == 401
                assert (await client.post(url, headers=bearer(other_token), **_upload())).status_code == 404
                assert (await client.post(f"/api/businesses/{uuid4()}/captures/photo", **_upload())).status_code == 401
        assert fakes.nebius_calls == 0 and await repo.list_captures(bid) == []
