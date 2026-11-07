"""Tests for the style pack loader."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from sqlalchemy import delete

import contentbu.style.loader as loader_module
from contentbu.models import Business
from contentbu.repository import MemoryRepository, NotFoundError
from contentbu.style import (
    StylePack,
    UnknownStylePackError,
    clear_style_pack_cache,
    load_style_pack,
    load_style_pack_for_business,
)

FAKE_PACK = '''
from contentbu.style import Network, PromptTemplate


class Pack:
    slug = {slug!r}
    generation_prompt = PromptTemplate("g")
    idea_prompt = PromptTemplate("i")
    classification_prompt = PromptTemplate("c")
    review_prompt = PromptTemplate("r")

    def network(self, slug):
        return self.networks()[slug]

    def networks(self):
        return {{"n": Network(slug="n", max_length={limit}, display_name="N")}}

    @property
    def deterministic_checks(self):
        return []

    @property
    def advisory_rules(self):
        return []


def build_pack():
    return Pack()
'''


def _fake(apps: Path, folder: str, slug: str | None = None, limit: int = 10) -> None:
    d = apps / folder / "style"
    d.mkdir(parents=True)
    (d / "pack.py").write_text(
        FAKE_PACK.format(slug=slug or folder, limit=limit), encoding="utf-8"
    )


@pytest.fixture(autouse=True)
def _fresh_cache():
    clear_style_pack_cache()
    yield
    clear_style_pack_cache()


def test_loads_professional_services_by_slug():
    pack = load_style_pack("professional-services")
    assert isinstance(pack, StylePack)
    assert pack.slug == "professional-services"
    assert set(pack.networks()) == {"x", "linkedin"}


def test_pack_is_cached_per_slug():
    assert load_style_pack("professional-services") is load_style_pack(
        "professional-services"
    )


def test_unknown_slug_names_the_slug(tmp_path):
    with pytest.raises(UnknownStylePackError, match="no-such-industry") as exc:
        load_style_pack("no-such-industry", tmp_path)
    assert exc.value.slug == "no-such-industry"


def test_folder_without_build_pack_is_rejected(tmp_path):
    d = tmp_path / "broken" / "style"
    d.mkdir(parents=True)
    (d / "pack.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(UnknownStylePackError, match="broken.*build_pack"):
        load_style_pack("broken", tmp_path)


def test_non_pack_object_is_rejected(tmp_path):
    d = tmp_path / "bad" / "style"
    d.mkdir(parents=True)
    (d / "pack.py").write_text("def build_pack():\n    return object()\n", encoding="utf-8")
    with pytest.raises(UnknownStylePackError, match="StylePack"):
        load_style_pack("bad", tmp_path)


def test_two_packs_coexist(tmp_path):
    _fake(tmp_path, "alpha", limit=10)
    _fake(tmp_path, "beta", limit=20)
    a = load_style_pack("alpha", tmp_path)
    b = load_style_pack("beta", tmp_path)
    assert (a.slug, b.slug) == ("alpha", "beta")
    assert a.network("n").max_length == 10
    assert b.network("n").max_length == 20
    assert load_style_pack("alpha", tmp_path) is a


def test_apps_dir_from_env(tmp_path, monkeypatch):
    _fake(tmp_path, "envind")
    monkeypatch.setenv("CONTENTBU_APPS_DIR", str(tmp_path))
    assert load_style_pack("envind").slug == "envind"


def test_slug_mismatch_is_rejected(tmp_path):
    _fake(tmp_path, "folder", slug="other")
    with pytest.raises(UnknownStylePackError, match="other.*folder"):
        load_style_pack("folder", tmp_path)


@pytest.mark.parametrize(
    "slug", ["..", ".", "", "../x", "a/b", "a\\b", "/etc", "../../apps/professional-services"]
)
def test_traversal_slug_is_rejected(tmp_path, slug):
    _fake(tmp_path, "alpha")
    with pytest.raises(UnknownStylePackError):
        load_style_pack(slug, tmp_path)


def test_loader_source_names_no_industry():
    src = inspect.getsource(loader_module).lower()
    for name in ("professional", "construction", "restaurant", "contabu"):
        assert name not in src


@pytest.mark.integration
async def test_loads_pack_for_business_row(session_factory):
    async with session_factory() as s:
        biz = Business(style_pack="professional-services")
        s.add(biz)
        await s.commit()
        biz_id = biz.id
    try:
        async with session_factory() as s:
            pack = await load_style_pack_for_business(s, biz_id)
            assert pack.slug == "professional-services"
            with pytest.raises(NotFoundError):
                from uuid import uuid4

                await MemoryRepository(s).get_style_pack_slug(uuid4())
    finally:
        async with session_factory() as s:
            await s.execute(delete(Business).where(Business.id == biz_id))
            await s.commit()


@pytest.mark.integration
async def test_business_with_unknown_slug_raises(session_factory, tmp_path):
    async with session_factory() as s:
        biz = Business(style_pack="ghost-industry")
        s.add(biz)
        await s.commit()
        biz_id = biz.id
    try:
        async with session_factory() as s:
            with pytest.raises(UnknownStylePackError, match="ghost-industry"):
                await load_style_pack_for_business(s, biz_id, tmp_path)
    finally:
        async with session_factory() as s:
            await s.execute(delete(Business).where(Business.id == biz_id))
            await s.commit()
