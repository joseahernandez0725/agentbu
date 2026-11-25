"""Construction Property K1: the privacy boundary for photos, with the database ``PhotoStore`` (``capture_photos``).

A fake describer returns arbitrary text, a fake classifier an arbitrary label, and the override flag is
arbitrary. Personal without override: no capture row, no photo row, counter +1, and the response holds none of
the note, the description or a photo path. Every kept capture has exactly one photo row that ``get`` returns. A
failing commit leaves neither a capture nor a photo row. Plus the K9 regression: the professional-services pack
refuses the photo route.
"""
from __future__ import annotations

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from photo_support import make_image, temp_construction_business
from sqlalchemy import func, select

from contentbu.api.app import create_app
from contentbu.components import Classification, FakeClassifier, FakeIdeaGenerator, FakePhotoDescriber
from contentbu.limits import ContentBuLimits
from agentbu.models import Capture, CapturePhoto
from contentbu.services.capture import CaptureDeps
from contentbu.services.photo_capture import PhotoCaptureDeps, submit_photo_capture
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("construction")
PHOTO = make_image("JPEG", size=(40, 30))

_free_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), max_size=60
)
_op = st.fixed_dictionaries(
    {
        "note": _free_text | st.sampled_from(["", "Válvula nueva en la cocina", "Replaced 2 GFCI outlets"]),
        "description": _free_text | st.sampled_from(["A copper pipe.", "It is in Hayward. A new valve."]),
        "label": st.sampled_from([Classification.BUSINESS_RELEVANT, Classification.PERSONAL]),
        "override": st.booleans(),
        "fail_commit": st.integers(0, 9).map(lambda n: n == 0),  # about one op in ten fails to commit
    }
)


def _discard(note: str, description: str) -> dict:
    return {"note": note, "description": description, "label": Classification.PERSONAL, "override": False, "fail_commit": False}


async def _counts(session, bid) -> tuple[int, int]:
    captures = await session.scalar(select(func.count()).select_from(Capture).where(Capture.business_id == bid))
    photos = await session.scalar(
        select(func.count()).select_from(CapturePhoto).join(Capture, Capture.id == CapturePhoto.capture_id)
        .where(Capture.business_id == bid)
    )
    return captures, photos


# Feature: construction, Property K1
@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(ops=st.lists(_op, min_size=1, max_size=5))
# Discarded texts that are pieces or words of the fixed response; each one failed the old substring oracle.
@example(ops=[_discard(note="", description="tru"), _discard(note="true", description="null"), _discard(note="idea", description="")])
async def test_k1_privacy_boundary_for_photos(session_factory, ops):
    async with temp_construction_business(session_factory) as (repo, session, bid):
        expected_kept = 0
        expected_discarded = 0
        for op in ops:
            describer = FakePhotoDescriber(default=op["description"])
            classifier = FakeClassifier(default=op["label"])
            deps = PhotoCaptureDeps(
                capture=CaptureDeps(repo, classifier, FakeIdeaGenerator()), describer=describer, style_pack=PACK
            )
            before = await _counts(session, bid)
            discarded_before = await repo.get_discarded_count(bid)
            personal = op["label"] is Classification.PERSONAL and not op["override"]
            original_commit = session.commit
            if op["fail_commit"] and not personal:

                async def failing_commit():
                    raise RuntimeError("commit failed")

                session.commit = failing_commit  # type: ignore[method-assign]
            try:
                result = await submit_photo_capture(deps, bid, PHOTO, op["note"], op["override"])
            except RuntimeError as exc:
                assert op["fail_commit"] and not personal and str(exc) == "commit failed"
                session.commit = original_commit  # type: ignore[method-assign]
                assert await _counts(session, bid) == before  # neither capture nor photo row
                continue
            except ValueError:
                # Nothing usable and no note (photo_needs_note): refused before classification.
                assert not op["note"].strip()
                session.commit = original_commit  # type: ignore[method-assign]
                assert await _counts(session, bid) == before
                continue
            finally:
                session.commit = original_commit  # type: ignore[method-assign]
            assert classifier.call_count == (0 if op["override"] else 1)
            if personal:
                expected_discarded += 1
                assert result.idea is None
                assert await _counts(session, bid) == before
                assert await repo.get_discarded_count(bid) == discarded_before + 1
                # Exact oracle: the discard response is the counter and the override flag, nothing else. A substring search
                # for the note or description here failed by chance whenever a generated text was a piece of the fixed JSON
                # ("tru" in "true"; as a whole word, "true", "null" or "idea").
                assert result.model_dump() == {
                    "discarded_count": discarded_before + 1,
                    "override_available": True,
                    "idea": None,
                }
            else:
                expected_kept += 1
                assert result.idea is not None
                assert await _counts(session, bid) == (before[0] + 1, before[1] + 1)
                (cap,) = result.idea.captures
                assert cap.media_type == "photo"
                stored = await repo.photo_store.get(cap.id)
                assert stored[:3] == b"\xff\xd8\xff"
        captures, photos = await _counts(session, bid)
        assert captures == photos == expected_kept  # exactly one photo row per kept capture
        assert await repo.get_discarded_count(bid) == expected_discarded


# Feature: construction, Property K9 (professional-services regression: the photo route is refused)
async def test_k9_professional_services_refuses_the_photo_route(session_factory):
    fakes = FakeComponents()
    app = create_app(session_factory, component_factory=fakes.factory, limits=ContentBuLimits())
    async with temp_construction_business(session_factory, pack="professional-services") as (repo, session, bid):
        token = await issue_token(session_factory, bid)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            res = await client.post(
                f"/api/businesses/{bid}/captures/photo",
                headers=bearer(token),
                data={"note": "a note"},
                files={"photo": ("p.jpg", PHOTO, "image/jpeg")},
            )
            setup = await client.get(f"/api/businesses/{bid}/app")
        assert res.status_code == 422 and res.json()["code"] == "photo_not_accepted"
        assert setup.json()["capture_inputs"] == ["text"]
        assert fakes.nebius_calls == 0 and await _counts(session, bid) == (0, 0)
