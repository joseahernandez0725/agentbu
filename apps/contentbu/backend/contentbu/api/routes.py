"""Thin routers under ``/api``, all scoped by ``business_id`` in the path.

Routes validate input with Pydantic and delegate to the service layer. Errors
are mapped to HTTP statuses centrally in :mod:`agentbu.api.app`.
"""

from __future__ import annotations

import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError

from agentbu.api.deps import SessionDep
from contentbu.api.deps import ContentRepoDep, PipelineDep, StylePackDep
from agentbu.auth.deps import (
    EXTENSION_AUTH,
    EXTENSION_CAPTURE_LIMIT,
    PWA_AUTH,
    PWA_CAPTURE_LIMIT,
    PWA_GENERATION_LIMIT,
    PWA_TOKEN_AUTH,
)
from agentbu.auth.tokens import AuthContext
from agentbu.media.store import build_photo_store
from agentbu.tools.public import ModeDep
from contentbu.pack import load_style_pack
from agentbu.style.types import Network
from agentbu.origin import CaptureOrigin, SourceLink
from agentbu.profile_rules import find_todo_markers, validate_default_languages, validate_rule_data
from agentbu.repository import BusinessProfileInput, NotFoundError
from contentbu.repository import ContentRepository
from agentbu.schemas import (
    BusinessOut,
    BusinessProfileOut,
    CaptureOut,
    DiscardedCountOut,
    NebiusCallLogOut,
    UpdateProfileIn,
)
from contentbu.schemas import (
    AddSourcesIn,
    AttachResearchIn,
    AppSetupOut,
    CaptureSubmitIn,
    CaptureSubmitOut,
    ContentPostOut,
    DemoBusinessOut,
    DroppedClaimOut,
    EditPostIn,
    ExtensionCaptureIn,
    GeneratedPostOut,
    GeneratePostIn,
    IdeaOut,
    IdeaStatus,
    MarkPostedIn,
    MeOut,
    NetworkOut,
    PostStatus,
)
from agentbu.style.capabilities import pack_capture_inputs, pack_languages, resolve_post_languages
from contentbu.services.photo_capture import (
    PhotoCaptureDeps,
    PhotoNotAcceptedError,
    ensure_accepts_photos,
    submit_photo_capture,
)
from contentbu.services.research import attach_research
from contentbu.services import (
    CaptureDeps,
    EditDeps,
    GenerationDeps,
    SourceDeps,
    add_sources,
    approve_post,
    edit_post,
    generate_content,
    mark_posted,
    reject_idea,
    submit_capture,
)

router = APIRouter(prefix="/api/businesses/{business_id}")


class PhotoTooLargeError(ValueError):
    """The photo is above ``PHOTO_MAX_BYTES`` (maps to 413 ``photo_too_large``)."""

# Routes that write data or spend Nebius calls need a ``pwa`` token of the business in the
# path (capture spec, Requirement 7). Every GET stays open for the public demo.
_AUTH = [Depends(PWA_AUTH)]
_CAPTURE_LIMITED = [Depends(PWA_AUTH), Depends(PWA_CAPTURE_LIMIT)]
_GENERATION_LIMITED = [Depends(PWA_AUTH), Depends(PWA_GENERATION_LIMIT)]


def _network_out(n: Network) -> NetworkOut:
    return NetworkOut(
        slug=n.slug,
        display_name=n.display_name,
        max_length=n.max_length,
        open_url=n.open_url,
        text_param=n.text_param,
        post_domains=list(n.post_domains),
    )


# -- business and profile ------------------------------------------------------


@router.get("", response_model=BusinessOut)
async def get_business(business_id: UUID, repo: ContentRepoDep) -> BusinessOut:
    return BusinessOut.model_validate(await repo.get_business(business_id))


@router.get("/profile", response_model=BusinessProfileOut)
async def get_profile(business_id: UUID, repo: ContentRepoDep) -> BusinessProfileOut:
    return BusinessProfileOut.model_validate(await repo.get_profile(business_id))


@router.put("/profile", response_model=BusinessProfileOut, dependencies=_AUTH)
async def put_profile(
    business_id: UUID, body: UpdateProfileIn, repo: ContentRepoDep, style_pack: StylePackDep
) -> BusinessProfileOut:
    # Same two checks as the seed. Failures name the field and never echo the submitted value.
    problems: list[dict[str, object]] = []
    for path in find_todo_markers(body.model_dump(mode="json")):
        problems.append({"loc": ["body", *re.split(r"[.\[\]]+", path.rstrip("]"))], "msg": "replace the placeholder with a real value"})
    for issue in validate_rule_data(style_pack, body.rule_data):
        problems.append({"loc": ["body", "rule_data", issue.field], "msg": issue.message})
    for issue in validate_default_languages(style_pack, body.default_languages):
        problems.append({"loc": ["body", issue.field], "msg": issue.message})
    if problems:
        raise RequestValidationError(problems)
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
            rule_data=dict(body.rule_data),
            owner_language=body.owner_language,
            business_facts=body.business_facts.as_dict(),
            default_languages=tuple(body.default_languages),
            public_info=body.public_info.as_dict() if body.public_info is not None else None,
        ),
    )
    return BusinessProfileOut.model_validate(saved)


# -- app setup ----------------------------------------------------------------


@router.get("/app", response_model=AppSetupOut)
async def get_app_setup(
    business_id: UUID, repo: ContentRepoDep, style_pack: StylePackDep
) -> AppSetupOut:
    """How the PWA configures itself: capture screens, languages, networks. No profile content."""
    profile = await repo.get_profile(business_id)
    return AppSetupOut(
        business_name=profile.name,
        industry=style_pack.slug,
        capture_inputs=list(pack_capture_inputs(style_pack)),
        languages=list(pack_languages(style_pack)),
        default_languages=list(resolve_post_languages(style_pack, None, profile.default_languages)),
        owner_language=profile.owner_language,
        networks=[_network_out(n) for n in style_pack.networks().values()],
    )


# -- networks -----------------------------------------------------------------


@router.get("/networks", response_model=list[NetworkOut])
async def list_networks(style_pack: StylePackDep) -> list[NetworkOut]:
    """The networks of this business's style pack (the web code hard-codes none)."""
    return [_network_out(n) for n in style_pack.networks().values()]


# -- captures -----------------------------------------------------------------


@router.post(
    "/captures",
    response_model=CaptureSubmitOut,
    response_model_exclude_none=True,
    dependencies=_CAPTURE_LIMITED,
)
async def post_capture(
    business_id: UUID,
    body: CaptureSubmitIn,
    request: Request,
    response: Response,
    repo: ContentRepoDep,
    pipeline: PipelineDep,
) -> CaptureSubmitOut:
    limits = request.app.state.limits
    c = pipeline.components
    result = await submit_capture(
        CaptureDeps(
            repo,
            c.classifier,
            c.idea_generator,
            max_content_chars=limits.max_content_chars,
            max_sources=limits.max_sources,
        ),
        business_id,
        body.content,
        body.owner_override,
        # The PWA is the manual channel: the token's label, not the client, decides that.
        CaptureOrigin(
            source_type="manual",
            source_url=body.source_url,
            source_title=body.source_title,
            sources=tuple(SourceLink(s.url, s.title) for s in body.sources),
        ),
    )
    if result.idea is not None:
        response.status_code = status.HTTP_201_CREATED
    return result


@router.post(
    "/captures/photo",
    response_model=CaptureSubmitOut,
    response_model_exclude_none=True,
    dependencies=_CAPTURE_LIMITED,
)
async def post_photo_capture(
    business_id: UUID,
    request: Request,
    response: Response,
    repo: ContentRepoDep,
    pipeline: PipelineDep,
    photo: UploadFile = File(...),  # noqa: B008
    note: str = Form(""),
    owner_override: bool = Form(False),
) -> CaptureSubmitOut:
    """A photo with an optional note: described, filtered, classified, then kept or discarded.

    ``UploadLimit`` has already refused an oversized body (413) before this runs; the read below is the
    second guard. The client's file name and declared content type are never used.
    """
    limits = request.app.state.limits
    ensure_accepts_photos(pipeline.style_pack)  # before reading the photo or calling Nebius
    raw = await photo.read(limits.photo_max_bytes + 1)
    if len(raw) > limits.photo_max_bytes:
        raise PhotoTooLargeError()
    c = pipeline.components
    if c.photo_describer is None:
        raise PhotoNotAcceptedError()
    result = await submit_photo_capture(
        PhotoCaptureDeps(
            capture=CaptureDeps(
                repo,
                c.classifier,
                c.idea_generator,
                max_content_chars=limits.max_content_chars,
                max_sources=limits.max_sources,
            ),
            describer=c.photo_describer,
            style_pack=pipeline.style_pack,
            max_note_chars=limits.photo_note_max_chars,
            max_pixels=limits.photo_max_pixels,
        ),
        business_id,
        raw,
        note,
        owner_override,
    )
    if result.idea is not None:
        response.status_code = status.HTTP_201_CREATED
    return result


@router.post(
    "/captures/{capture_id}/sources", response_model=CaptureOut, dependencies=_AUTH
)
async def add_capture_sources(
    business_id: UUID,
    capture_id: UUID,
    body: AddSourcesIn,
    request: Request,
    repo: ContentRepoDep,
    style_pack: StylePackDep,
) -> CaptureOut:
    """Give an existing capture a source: it becomes verified and its posts are re-checked."""
    return await add_sources(
        SourceDeps(repo, style_pack, request.app.state.limits.max_sources),
        business_id,
        capture_id,
        [SourceLink(s.url, s.title) for s in body.sources],
    )


@router.get("/captures", response_model=list[CaptureOut])
async def list_captures(business_id: UUID, repo: ContentRepoDep) -> list[CaptureOut]:
    return [CaptureOut.model_validate(c) for c in await repo.list_captures(business_id)]


@router.get("/captures/{capture_id}/photo")
async def get_capture_photo(
    business_id: UUID, capture_id: UUID, repo: ContentRepoDep, download: bool = False
) -> Response:
    """The stored photo of a photo capture. Open read: every stored photo is one the owner uploaded to publish.

    The capture must belong to the business and be a photo; anything else is the same 404.
    """
    capture = await repo.get_capture(business_id, capture_id)  # NotFoundError: missing or another business's
    if capture.media_type != "photo":
        raise NotFoundError(f"capture {capture_id} has no photo")
    try:
        data = await repo.photo_store.get(capture_id)
    except KeyError:
        raise NotFoundError(f"capture {capture_id} has no photo") from None
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            # The bytes of a capture never change, so the answer can be cached for good.
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": 'attachment; filename="photo.jpg"' if download else "inline",
        },
    )


@router.get("/discarded-count", response_model=DiscardedCountOut)
async def discarded_count(business_id: UUID, repo: ContentRepoDep) -> DiscardedCountOut:
    return DiscardedCountOut(discarded_count=await repo.get_discarded_count(business_id))


# -- ideas --------------------------------------------------------------------


@router.get("/ideas", response_model=list[IdeaOut])
async def list_ideas(
    business_id: UUID, repo: ContentRepoDep, status: IdeaStatus | None = None
) -> list[IdeaOut]:
    return [IdeaOut.model_validate(i) for i in await repo.list_ideas(business_id, status)]


@router.post("/ideas/{idea_id}/reject", response_model=IdeaOut, dependencies=_AUTH)
async def reject(business_id: UUID, idea_id: UUID, repo: ContentRepoDep) -> IdeaOut:
    return await reject_idea(repo, business_id, idea_id)


@router.post("/ideas/{idea_id}/captures", response_model=IdeaOut, dependencies=_AUTH)
async def attach_idea_research(
    business_id: UUID, idea_id: UUID, body: AttachResearchIn, repo: ContentRepoDep
) -> IdeaOut:
    """Add one of the owner's research captures to a ``new`` idea. No Nebius call, so no rate slot."""
    return await attach_research(repo, business_id, idea_id, body.capture_id)


@router.post(
    "/ideas/{idea_id}/generate",
    response_model=GeneratedPostOut,
    dependencies=_GENERATION_LIMITED,
)
async def generate(
    business_id: UUID,
    idea_id: UUID,
    body: GeneratePostIn,
    repo: ContentRepoDep,
    pipeline: PipelineDep,
    request: Request,
    mode: ModeDep,
) -> GeneratedPostOut:
    # Demo mode (lean-base): a business the deployment declares as a public demo, asked without the judges' code, shows a post
    # generated earlier, marked ``demo``, and spends no Nebius call. Every other business, and a request with the code, is live.
    if mode == "demo" and business_id in getattr(request.app.state.limits, "public_demo_business_ids", ()):
        return await _earlier_post(repo, business_id, idea_id, body.network)
    c = pipeline.components
    result = await generate_content(
        GenerationDeps(repo, c.generator, c.llm_reviewer, pipeline.style_pack),
        business_id,
        idea_id,
        body.network,
        body.languages,
    )
    return GeneratedPostOut(
        **result.post.model_dump(),
        dropped_claims=[
            DroppedClaimOut(
                text=d.text,
                source_capture_id=d.source_capture_id,
                reason=d.reason,
                code=d.code,
            )
            for d in result.dropped_claims
        ],
    )


async def _earlier_post(repo: ContentRepository, business_id: UUID, idea_id: UUID, network: str) -> GeneratedPostOut:
    """The newest post generated earlier for the idea and network, else for the network, else any, marked ``demo``."""
    posts = await repo.list_posts(business_id)
    candidates = (
        [p for p in posts if p.idea_id == idea_id and p.network == network]
        or [p for p in posts if p.network == network]
        or posts
    )
    if not candidates:
        raise NotFoundError("no earlier post to show")
    shown = ContentPostOut.model_validate(candidates[-1])  # list_posts is oldest first
    return GeneratedPostOut(**shown.model_dump(), dropped_claims=[], demo=True)


# -- posts --------------------------------------------------------------------


@router.get("/posts", response_model=list[ContentPostOut])
async def list_posts(
    business_id: UUID, repo: ContentRepoDep, status: PostStatus | None = None
) -> list[ContentPostOut]:
    return [ContentPostOut.model_validate(p) for p in await repo.list_posts(business_id, status)]


@router.get("/posts/{post_id}", response_model=ContentPostOut)
async def get_post(business_id: UUID, post_id: UUID, repo: ContentRepoDep) -> ContentPostOut:
    return ContentPostOut.model_validate(await repo.get_post(business_id, post_id))


@router.put(
    "/posts/{post_id}", response_model=ContentPostOut, dependencies=_GENERATION_LIMITED
)
async def put_post(
    business_id: UUID,
    post_id: UUID,
    body: EditPostIn,
    repo: ContentRepoDep,
    pipeline: PipelineDep,
) -> ContentPostOut:
    return await edit_post(
        EditDeps(repo, pipeline.components.llm_reviewer, pipeline.style_pack),
        business_id,
        post_id,
        body.texts if body.texts is not None else body.post_text,
    )


@router.post("/posts/{post_id}/approve", response_model=ContentPostOut, dependencies=_AUTH)
async def approve(business_id: UUID, post_id: UUID, repo: ContentRepoDep) -> ContentPostOut:
    return await approve_post(repo, business_id, post_id)


@router.post("/posts/{post_id}/post", response_model=ContentPostOut, dependencies=_AUTH)
async def post_it(
    business_id: UUID,
    post_id: UUID,
    repo: ContentRepoDep,
    style_pack: StylePackDep,
    body: MarkPostedIn | None = None,
) -> ContentPostOut:
    """Mark an approved post as posted, with the optional public link (https, on the network's declared domains)."""
    return await mark_posted(repo, business_id, post_id, body.url if body else None, style_pack)


# -- Nebius logs --------------------------------------------------------------


@router.get("/nebius-logs", response_model=list[NebiusCallLogOut])
async def nebius_logs(business_id: UUID, repo: ContentRepoDep) -> list[NebiusCallLogOut]:
    return [NebiusCallLogOut.model_validate(r) for r in await repo.list_nebius_logs(business_id)]


# -- extension channel (hybrid-capture task 7.1) ---------------------------------
# No business in the path: the ``extension`` token alone decides it. Same pipeline and result shape as the PWA route.
extension_router = APIRouter(prefix="/api/extension")
ExtensionAuthDep = Annotated[AuthContext, Depends(EXTENSION_AUTH)]


@extension_router.post(
    "/captures",
    response_model=CaptureSubmitOut,
    response_model_exclude_none=True,
    dependencies=[Depends(EXTENSION_CAPTURE_LIMIT)],
)
async def post_extension_capture(
    body: ExtensionCaptureIn,
    request: Request,
    response: Response,
    session: SessionDep,
    auth: ExtensionAuthDep,
) -> CaptureSubmitOut:
    limits = request.app.state.limits
    repo = ContentRepository(session, build_photo_store(limits.photo_store, session))
    await repo.get_business(auth.business_id)  # NotFoundError -> 404
    style_pack = load_style_pack(await repo.get_style_pack_slug(auth.business_id), request.app.state.contentbu_industries_dir)
    c = await request.app.state.component_factory(repo, auth.business_id, style_pack)
    result = await submit_capture(
        CaptureDeps(
            repo,
            c.classifier,
            c.idea_generator,
            max_content_chars=limits.max_content_chars,
            max_sources=limits.max_sources,
        ),
        auth.business_id,
        body.content,
        False,  # no owner override on this channel
        # The token's label, not the client, decides the channel.
        CaptureOrigin(
            source_type="extension",
            source_url=body.source_url,
            source_title=body.source_title,
            origin_app=body.origin_app.strip(),
            sources=tuple(SourceLink(s.url, s.title) for s in body.sources),
        ),
    )
    if result.idea is not None:
        response.status_code = status.HTTP_201_CREATED
    return result


# -- businesses of a device (publishing spec, Part B) -----------------------------------------------------------------
# No business in the path: the token alone decides it (``/me``), or the deployment's own list does (``/demo-businesses``).
devices_router = APIRouter(prefix="/api")
PwaTokenAuthDep = Annotated[AuthContext, Depends(PWA_TOKEN_AUTH)]


@devices_router.get("/me", response_model=MeOut)
async def get_me(session: SessionDep, auth: PwaTokenAuthDep, request: Request) -> MeOut:
    """Which business a ``pwa`` token belongs to: its id, name and industry, and nothing else."""
    repo = ContentRepository(session, build_photo_store(request.app.state.limits.photo_store, session))
    profile = await repo.get_profile(auth.business_id)  # NotFoundError -> 404
    return MeOut(id=auth.business_id, name=profile.name, industry=await repo.get_style_pack_slug(auth.business_id))


@devices_router.get("/demo-businesses", response_model=list[DemoBusinessOut])
async def list_demo_businesses(session: SessionDep, request: Request) -> list[DemoBusinessOut]:
    """The businesses this deployment declares as public demos (``PUBLIC_DEMO_BUSINESS_IDS``): id and name. Open, no parameters."""
    repo = ContentRepository(session, build_photo_store(request.app.state.limits.photo_store, session))
    out: list[DemoBusinessOut] = []
    for business_id in request.app.state.limits.public_demo_business_ids:
        try:
            profile = await repo.get_profile(business_id)
        except NotFoundError:
            continue  # a listed id that no longer exists is skipped
        out.append(DemoBusinessOut(id=business_id, name=profile.name))
    return out
