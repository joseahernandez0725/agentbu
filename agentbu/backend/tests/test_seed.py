"""Tests for the business seed loader (real test DB, schema from conftest)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select

from agentbu import seed
from agentbu.models import Business, BusinessProfile
from agentbu.seed import SeedError, load_industry, main

pytestmark = pytest.mark.integration

INDUSTRY = "professional-services"


@pytest.fixture
async def session(session_factory):
    created: list = []
    async with session_factory() as s:
        s.info["created"] = created
        yield s
    async with session_factory() as s:
        await s.execute(delete(Business).where(Business.id.in_(created)))
        await s.commit()


async def _load(session, *args, **kwargs):
    results = await load_industry(session, *args, **kwargs)
    session.info["created"].extend(r.business_id for r in results)
    return results


def _write(apps: Path, industry: str, folder: str, data) -> None:
    d = apps / industry / "businesses" / folder
    d.mkdir(parents=True)
    (d / "profile.json").write_text(
        data if isinstance(data, str) else json.dumps(data), encoding="utf-8"
    )


def _profile(name: str, industry: str = "acme") -> dict:
    return {
        "style_pack": industry,
        "profile": {"name": name, "topics": [f"{name} topic"], "hard_rules": ["r"]},
    }


async def _counts(session_factory, ids):
    async with session_factory() as s:
        biz = await s.scalar(
            select(func.count()).select_from(Business).where(Business.id.in_(ids))
        )
        prof = await s.scalar(
            select(func.count())
            .select_from(BusinessProfile)
            .where(BusinessProfile.business_id.in_(ids))
        )
    return biz, prof


async def test_loads_contabu_twice_idempotently(session, session_factory):
    expected = json.loads(
        (seed.DEFAULT_INDUSTRIES_DIR / INDUSTRY / "businesses" / "contabu" / "profile.json")
        .read_text(encoding="utf-8")
    )
    first = await _load(session, INDUSTRY, "contabu")
    second = await _load(session, INDUSTRY, "contabu")

    assert first[0].created is True and second[0].created is False
    assert first[0].business_id == second[0].business_id
    assert await _counts(session_factory, [first[0].business_id]) == (1, 1)

    async with session_factory() as s:
        biz = await s.get(Business, first[0].business_id)
        prof = await s.scalar(
            select(BusinessProfile).where(BusinessProfile.business_id == biz.id)
        )
        assert biz.style_pack == expected["style_pack"] == INDUSTRY
        for key, value in expected["profile"].items():
            assert getattr(prof, key) == value


async def test_second_run_updates_to_file_values(session, session_factory, tmp_path):
    data = _profile("Acme")
    _write(tmp_path, "acme", "acme", data)
    first = (await _load(session, "acme", "acme", tmp_path))[0]

    data["profile"]["topics"] = ["changed"]
    data["profile"]["description"] = "new"
    (tmp_path / "acme/businesses/acme/profile.json").write_text(json.dumps(data))
    second = (await _load(session, "acme", "acme", tmp_path))[0]

    assert second.business_id == first.business_id and not second.created
    assert await _counts(session_factory, [first.business_id]) == (1, 1)
    async with session_factory() as s:
        prof = await s.scalar(
            select(BusinessProfile).where(
                BusinessProfile.business_id == first.business_id
            )
        )
        assert prof.topics == ["changed"] and prof.description == "new"


async def test_loads_every_business_of_industry(session, session_factory, tmp_path):
    _write(tmp_path, "acme", "one", _profile("One"))
    _write(tmp_path, "acme", "two", _profile("Two"))
    (tmp_path / "acme/businesses/empty").mkdir()  # no profile.json: ignored

    results = await _load(session, "acme", None, tmp_path)
    assert sorted(r.business for r in results) == ["one", "two"]
    ids = [r.business_id for r in results]
    assert len(set(ids)) == 2
    assert await _counts(session_factory, ids) == (2, 2)

    again = await _load(session, "acme", None, tmp_path)
    assert sorted(r.business_id for r in again) == sorted(ids)


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        {"style_pack": "acme"},  # missing profile
        {"style_pack": "acme", "profile": {"name": ""}},  # empty name
        {"style_pack": "acme", "profile": {"name": "X", "topics": "oops"}},
    ],
)
async def test_invalid_file_fails_and_writes_nothing(
    session, session_factory, tmp_path, content
):
    _write(tmp_path, "acme", "good", _profile("Good"))
    _write(tmp_path, "acme", "bad", content)
    with pytest.raises(SeedError):
        await load_industry(session, "acme", None, tmp_path)
    async with session_factory() as s:
        assert (
            await s.scalar(
                select(func.count())
                .select_from(BusinessProfile)
                .where(BusinessProfile.name == "Good")
            )
        ) == 0


async def test_style_pack_must_match_industry_folder(session, tmp_path):
    _write(tmp_path, "acme", "x", _profile("X", industry="other"))
    with pytest.raises(SeedError, match="does not match"):
        await load_industry(session, "acme", "x", tmp_path)


async def test_missing_file_and_bad_names(session, tmp_path):
    with pytest.raises(SeedError, match="not found"):
        await load_industry(session, "acme", "nope", tmp_path)
    with pytest.raises(SeedError, match="invalid business name"):
        await load_industry(session, "acme", "../x", tmp_path)


def test_cli_reports_error_with_nonzero_exit(tmp_path, capsys):
    _write(tmp_path, "acme", "x", _profile("X", industry="other"))
    code = main(
        ["--industry", "acme", "--business", "x", "--apps-dir", str(tmp_path)]
    )
    assert code == 1
    assert "does not match" in capsys.readouterr().err
