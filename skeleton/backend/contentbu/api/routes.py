"""Thin routers under ``/api``, all scoped by ``business_id`` in the path.

Routes validate input with Pydantic and delegate to the service layer. Errors
are mapped to HTTP statuses centrally in :mod:`contentbu.api.app`.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Response, status

from contentbu.api.deps import PipelineDep, RepoDep, StylePackDep
from contentbu.repository import BusinessProfileInput
from contentbu.schemas import (
    BusinessOut,
    BusinessProfileOut,
    CaptureOut,
    CaptureSubmitIn,
    CaptureSubmitOut,
    ContentPostOut,
    DiscardedCountOut,
    DroppedClaimOut,
    EditPostIn,
    GeneratedPostOut,
    GeneratePostIn,
    IdeaOut,
    IdeaStatus,
    NebiusCallLogOut,
    NetworkOut,
    PostStatus,
    UpdateProfileIn,
)
from contentbu.services import (
    CaptureDeps,
    EditDeps,
    GenerationDeps,
    approve_post,
    edit_post,
    generate_content,
    mark_posted,
    reject_idea,
    submit_capture,
)

router = APIRouter(prefix="/api/businesses/{business_id}")


# -- business and profile ------------------------------------------------------


@router.get("", response_model=BusinessOut)
async def get_business(business_id: UUID, repo: RepoDep) -> BusinessOut:
    return BusinessOut.model_validate(await repo.get_business(business_id))


@router.get("/profile", response_model=BusinessProfileOut)
async def get_profile(business_id: UUID, repo: RepoDep) -> BusinessProfileOut:
    return BusinessProfileOut.model_validate(await repo.get_profile(business_id))


@router.put("/profile", response_model=BusinessProfileOut)
async def put_profile(
    business_id: UUID, body: UpdateProfileIn, repo: RepoDep
) -> BusinessProfileOut:
    saved = await repo.update_profile(
        business_id,
        BusinessProfileInput(
            name=body.name,
            description=body.description,
            audience=tuple(body.audience),
            topics=tuple(body.topics),
            trusted_sources=tuple(body.trusted_sources),
            voice_samples=tuple(body.voice_samples),
            hard_rules=tuple(body.hard_rules),
            timezone=body.timezone,
        ),
    )
    return BusinessProfileOut.model_validate(saved)


# -- networks -----------------------------------------------------------------


@router.get("/networks", response_model=list[NetworkOut])
async def list_networks(style_pack: StylePackDep) -> list[NetworkOut]:
    """The networks of this business's style pack (the web code hard-codes none)."""
    return [
        NetworkOut(slug=n.slug, display_name=n.display_name, max_length=n.max_length)
        for n in style_pack.networks().values()
    ]


# -- captures -----------------------------------------------------------------


@router.post("/captures", response_model=CaptureSubmitOut, response_model_exclude_none=True)
async def post_capture(
    business_id: UUID,
    body: CaptureSubmitIn,
    response: Response,
    repo: RepoDep,
    pipeline: PipelineDep,
) -> CaptureSubmitOut:
    c = pipeline.components
    result = await submit_capture(
        CaptureDeps(repo, c.classifier, c.idea_generator),
        business_id,
        body.content,
        body.owner_override,
    )
    if result.idea is not None:
        response.status_code = status.HTTP_201_CREATED
    return result


@router.get("/captures", response_model=list[CaptureOut])
async def list_captures(business_id: UUID, repo: RepoDep) -> list[CaptureOut]:
    return [CaptureOut.model_validate(c) for c in await repo.list_captures(business_id)]


@router.get("/discarded-count", response_model=DiscardedCountOut)
async def discarded_count(business_id: UUID, repo: RepoDep) -> DiscardedCountOut:
    return DiscardedCountOut(discarded_count=await repo.get_discarded_count(business_id))


# -- ideas --------------------------------------------------------------------


@router.get("/ideas", response_model=list[IdeaOut])
async def list_ideas(
    business_id: UUID, repo: RepoDep, status: IdeaStatus | None = None
) -> list[IdeaOut]:
    return [IdeaOut.model_validate(i) for i in await repo.list_ideas(business_id, status)]


@router.post("/ideas/{idea_id}/reject", response_model=IdeaOut)
async def reject(business_id: UUID, idea_id: UUID, repo: RepoDep) -> IdeaOut:
    return await reject_idea(repo, business_id, idea_id)


@router.post("/ideas/{idea_id}/generate", response_model=GeneratedPostOut)
async def generate(
    business_id: UUID,
    idea_id: UUID,
    body: GeneratePostIn,
    repo: RepoDep,
    pipeline: PipelineDep,
) -> GeneratedPostOut:
    c = pipeline.components
    result = await generate_content(
        GenerationDeps(repo, c.generator, c.llm_reviewer, pipeline.style_pack),
        business_id,
        idea_id,
        body.network,
    )
    return GeneratedPostOut(
        **result.post.model_dump(),
        dropped_claims=[
            DroppedClaimOut(
                text=d.text, source_capture_id=d.source_capture_id, reason=d.reason
            )
            for d in result.dropped_claims
        ],
    )


# -- posts --------------------------------------------------------------------


@router.get("/posts", response_model=list[ContentPostOut])
async def list_posts(
    business_id: UUID, repo: RepoDep, status: PostStatus | None = None
) -> list[ContentPostOut]:
    return [ContentPostOut.model_validate(p) for p in await repo.list_posts(business_id, status)]


@router.get("/posts/{post_id}", response_model=ContentPostOut)
async def get_post(business_id: UUID, post_id: UUID, repo: RepoDep) -> ContentPostOut:
    return ContentPostOut.model_validate(await repo.get_post(business_id, post_id))


@router.put("/posts/{post_id}", response_model=ContentPostOut)
async def put_post(
    business_id: UUID,
    post_id: UUID,
    body: EditPostIn,
    repo: RepoDep,
    pipeline: PipelineDep,
) -> ContentPostOut:
    return await edit_post(
        EditDeps(repo, pipeline.components.llm_reviewer, pipeline.style_pack),
        business_id,
        post_id,
        body.post_text,
    )


@router.post("/posts/{post_id}/approve", response_model=ContentPostOut)
async def approve(business_id: UUID, post_id: UUID, repo: RepoDep) -> ContentPostOut:
    return await approve_post(repo, business_id, post_id)


@router.post("/posts/{post_id}/post", response_model=ContentPostOut)
async def post_it(business_id: UUID, post_id: UUID, repo: RepoDep) -> ContentPostOut:
    return await mark_posted(repo, business_id, post_id)


# -- Nebius logs --------------------------------------------------------------


@router.get("/nebius-logs", response_model=list[NebiusCallLogOut])
async def nebius_logs(business_id: UUID, repo: RepoDep) -> list[NebiusCallLogOut]:
    return [NebiusCallLogOut.model_validate(r) for r in await repo.list_nebius_logs(business_id)]
