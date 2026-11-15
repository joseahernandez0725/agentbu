"""FastAPI dependencies: DB session, scoped repository, pipeline components.

The app is built by :func:`contentbu.api.app.create_app` from two injectable
pieces, stored on ``app.state``:

* ``session_factory``: an ``async_sessionmaker`` (tests point it at the test DB).
* ``component_factory``: an async callable building the LLM-backed
  :class:`Components` for one request. The default builds the Nebius
  implementations; tests inject fakes, so no test makes a live call.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from contentbu.components.idea_generator import NebiusIdeaGenerator
from contentbu.components.nebius import NebiusClient
from contentbu.components.protocols import (
    Classifier,
    Generator,
    IdeaGenerator,
    LLMReviewer,
)
from contentbu.components.classifier import NebiusClassifier
from contentbu.components.generator import NebiusGenerator
from contentbu.components.reviewer import NebiusLLMReviewer
from contentbu.components.vision import NebiusPhotoDescriber, PhotoDescriber
from contentbu.config import get_settings
from contentbu.media.store import build_photo_store
from contentbu.repository import MemoryRepository
from contentbu.style.loader import load_style_pack
from contentbu.style.types import StylePack


@dataclass(frozen=True)
class Components:
    """The LLM-backed pieces of the pipeline for one request."""

    classifier: Classifier
    idea_generator: IdeaGenerator
    generator: Generator
    llm_reviewer: LLMReviewer
    # Reads photos. None: this set of components cannot describe a photo.
    photo_describer: PhotoDescriber | None = None


ComponentFactory = Callable[[MemoryRepository, UUID, StylePack], Awaitable[Components]]


async def nebius_component_factory(
    repo: MemoryRepository, business_id: UUID, style_pack: StylePack
) -> Components:
    """Default factory: Nebius-backed components, logging calls through ``repo``."""
    settings = get_settings()
    client = NebiusClient(settings, log_sink=repo)
    profile = await repo.get_profile(business_id)
    rejected = [i.title for i in await repo.list_rejected_ideas(business_id)]
    return Components(
        classifier=NebiusClassifier(
            client, settings, business_id=business_id, style_pack=style_pack
        ),
        idea_generator=NebiusIdeaGenerator(
            client,
            settings,
            business_id=business_id,
            style_pack=style_pack,
            business_name=profile.name,
            rejected_ideas=rejected,
            timezone=profile.timezone,
        ),
        generator=NebiusGenerator(client, settings, business_id=business_id),
        llm_reviewer=NebiusLLMReviewer(client, settings, business_id=business_id),
        photo_describer=NebiusPhotoDescriber(client, settings, business_id=business_id),
    )


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_repo(business_id: UUID, session: SessionDep, request: Request) -> MemoryRepository:
    """Repository for the business in the path.

    Verifies the business exists first, so every route returns 404 for an
    unknown business (including list routes, which would otherwise answer ``[]``).
    """
    repo = MemoryRepository(session, build_photo_store(request.app.state.limits.photo_store, session))
    await repo.get_business(business_id)  # NotFoundError -> 404
    return repo


RepoDep = Annotated[MemoryRepository, Depends(get_repo)]


async def get_style_pack(request: Request, business_id: UUID, repo: RepoDep) -> StylePack:
    """The business's style pack alone (no LLM components are built)."""
    apps_dir: Path | str | None = request.app.state.apps_dir
    return load_style_pack(await repo.get_style_pack_slug(business_id), apps_dir)


StylePackDep = Annotated[StylePack, Depends(get_style_pack)]


@dataclass(frozen=True)
class PipelineContext:
    """Per-request pipeline inputs: style pack and components."""

    style_pack: StylePack
    components: Components


async def get_pipeline(request: Request, business_id: UUID, repo: RepoDep) -> PipelineContext:
    apps_dir: Path | str | None = request.app.state.apps_dir
    slug = await repo.get_style_pack_slug(business_id)
    style_pack = load_style_pack(slug, apps_dir)
    factory: ComponentFactory = request.app.state.component_factory
    return PipelineContext(style_pack, await factory(repo, business_id, style_pack))


PipelineDep = Annotated[PipelineContext, Depends(get_pipeline)]


__all__ = [
    "ComponentFactory",
    "Components",
    "PipelineContext",
    "PipelineDep",
    "RepoDep",
    "SessionDep",
    "StylePackDep",
    "get_pipeline",
    "get_repo",
    "get_session",
    "get_style_pack",
    "nebius_component_factory",
]
