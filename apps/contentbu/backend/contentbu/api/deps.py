"""FastAPI dependencies of ContentBu: pipeline components and the business's style pack.

``create_app`` (``contentbu.api.app``) stores two injectable pieces on ``app.state``:

* ``component_factory``: an async callable building the LLM-backed :class:`Components` for one request. The default
  builds the Nebius implementations; tests inject fakes, so no test makes a live call.
* ``contentbu_industries_dir``: where the ContentBu pack files are (``None``: the default).

The session dependency is the base's (``agentbu.api.deps``). The repository dependency is ContentBu's own
(:data:`ContentRepoDep`): the base's ``RepoDep`` with :class:`ContentRepository` (ideas and posts) instead of the base's class.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from agentbu.api.deps import SessionDep
from agentbu.components.nebius import NebiusClient
from agentbu.config import get_settings
from agentbu.media.store import build_photo_store
from contentbu.repository import ContentRepository
from contentbu.components.classifier import NebiusClassifier
from contentbu.components.generator import NebiusGenerator
from contentbu.components.idea_generator import NebiusIdeaGenerator
from contentbu.components.protocols import (
    Classifier,
    Generator,
    IdeaGenerator,
    LLMReviewer,
)
from contentbu.components.reviewer import NebiusLLMReviewer
from contentbu.components.vision import NebiusPhotoDescriber, PhotoDescriber
from contentbu.pack import StylePack, load_style_pack


@dataclass(frozen=True)
class Components:
    """The LLM-backed pieces of the pipeline for one request."""

    classifier: Classifier
    idea_generator: IdeaGenerator
    generator: Generator
    llm_reviewer: LLMReviewer
    # Reads photos. None: this set of components cannot describe a photo.
    photo_describer: PhotoDescriber | None = None


async def get_content_repo(business_id: UUID, session: SessionDep, request: Request) -> ContentRepository:
    """Repository for the business in the path, as the base's ``get_repo`` builds it.

    Verifies the business exists first, so every route returns 404 for an unknown business (including list routes,
    which would otherwise answer ``[]``).
    """
    repo = ContentRepository(session, build_photo_store(request.app.state.limits.photo_store, session))
    await repo.get_business(business_id)  # NotFoundError -> 404
    return repo


ContentRepoDep = Annotated[ContentRepository, Depends(get_content_repo)]

ComponentFactory = Callable[[ContentRepository, UUID, StylePack], Awaitable[Components]]


async def nebius_component_factory(
    repo: ContentRepository, business_id: UUID, style_pack: StylePack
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


async def get_style_pack(request: Request, business_id: UUID, repo: ContentRepoDep) -> StylePack:
    """The business's style pack alone (no LLM components are built)."""
    industries_dir: Path | str | None = request.app.state.contentbu_industries_dir
    return load_style_pack(await repo.get_style_pack_slug(business_id), industries_dir)


StylePackDep = Annotated[StylePack, Depends(get_style_pack)]


@dataclass(frozen=True)
class PipelineContext:
    """Per-request pipeline inputs: style pack and components."""

    style_pack: StylePack
    components: Components


async def get_pipeline(request: Request, business_id: UUID, repo: ContentRepoDep) -> PipelineContext:
    industries_dir: Path | str | None = request.app.state.contentbu_industries_dir
    slug = await repo.get_style_pack_slug(business_id)
    style_pack = load_style_pack(slug, industries_dir)
    factory: ComponentFactory = request.app.state.component_factory
    return PipelineContext(style_pack, await factory(repo, business_id, style_pack))


PipelineDep = Annotated[PipelineContext, Depends(get_pipeline)]

__all__ = [
    "ComponentFactory",
    "Components",
    "ContentRepoDep",
    "PipelineContext",
    "PipelineDep",
    "StylePackDep",
    "get_content_repo",
    "get_pipeline",
    "get_style_pack",
    "nebius_component_factory",
]
