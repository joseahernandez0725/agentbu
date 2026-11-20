"""Tests for the style pack loader."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from sqlalchemy import delete

import agentbu.style.loader as loader_module
import contentbu.pack as pack_module
from agentbu.models import Business
from agentbu.repository import NotFoundError
from contentbu.repository import ContentRepository
from agentbu.style import UnknownStylePackError
from contentbu.pack import StylePack, clear_style_pack_cache, load_style_pack, load_style_pack_for_business

FAKE_INDUSTRY = '''
class Industry:
    slug = {slug!r}
    languages = ("en",)
def build_industry():
    return Industry()
'''
FAKE_PACK = '''
from agentbu.style import Network, PromptTemplate
class Pack:
    slug = {slug!r}
    generation_prompt = PromptTemplate("g")
    idea_prompt = PromptTemplate("i")
    classification_prompt = PromptTemplate("c")
    review_prompt = PromptTemplate("r")
    def __init__(self, industry):
        self.languages = industry.languages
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
def build_pack(industry):
    return Pack(industry)
'''
def _fake(root: Path, folder: str, slug: str | None = None, limit: int = 10) -> None:
    """An industry half (``industries/<folder>/industry.py``) and a pack half (``packs/<folder>/pack.py``)."""
    inds = root / "industries" / folder
    inds.mkdir(parents=True)
    (inds / "industry.py").write_text(FAKE_INDUSTRY.format(slug=folder), encoding="utf-8")
    packs = root / "packs" / folder
    packs.mkdir(parents=True)
    (packs / "pack.py").write_text(FAKE_PACK.format(slug=slug or folder, limit=limit), encoding="utf-8")
def _load(root: Path, slug: str):
    return load_style_pack(slug, root / "packs", industries_dir=root / "industries")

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
        _load(tmp_path, "no-such-industry")
    assert exc.value.slug == "no-such-industry"


def test_folder_without_build_pack_is_rejected(tmp_path):
    _fake(tmp_path, "broken")
    (tmp_path / "packs" / "broken" / "pack.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(UnknownStylePackError, match="broken.*build_pack"):
        _load(tmp_path, "broken")


def test_non_pack_object_is_rejected(tmp_path):
    _fake(tmp_path, "bad")
    (tmp_path / "packs" / "bad" / "pack.py").write_text(
        "def build_pack(industry):\n    return object()\n", encoding="utf-8"
    )
    with pytest.raises(UnknownStylePackError, match="StylePack"):
        _load(tmp_path, "bad")


def test_two_packs_coexist(tmp_path):
    _fake(tmp_path, "alpha", limit=10)
    _fake(tmp_path, "beta", limit=20)
    a = _load(tmp_path, "alpha")
    b = _load(tmp_path, "beta")
    assert (a.slug, b.slug) == ("alpha", "beta")
    assert a.network("n").max_length == 10
    assert b.network("n").max_length == 20
    assert _load(tmp_path, "alpha") is a


def test_both_dirs_come_from_their_environment_variables(tmp_path, monkeypatch):
    _fake(tmp_path, "envind")
    monkeypatch.setenv("AGENTBU_INDUSTRIES_DIR", str(tmp_path / "industries"))
    monkeypatch.setenv("CONTENTBU_INDUSTRIES_DIR", str(tmp_path / "packs"))
    pack = load_style_pack("envind")
    assert pack.slug == "envind" and pack.languages == ("en",)


def test_slug_mismatch_is_rejected(tmp_path):
    _fake(tmp_path, "folder", slug="other")
    with pytest.raises(UnknownStylePackError, match="other.*folder"):
        _load(tmp_path, "folder")


@pytest.mark.parametrize(
    "slug", ["..", ".", "", "../x", "a/b", "a\\b", "/etc", "../../industries/professional-services"]
)
def test_traversal_slug_is_rejected(tmp_path, slug):
    _fake(tmp_path, "alpha")
    with pytest.raises(UnknownStylePackError):
        _load(tmp_path, slug)


def test_loader_sources_name_no_industry():
    for module in (loader_module, pack_module):
        src = inspect.getsource(module).lower()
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

                await ContentRepository(s).get_style_pack_slug(uuid4())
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
