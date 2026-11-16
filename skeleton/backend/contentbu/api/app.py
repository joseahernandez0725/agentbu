"""FastAPI application factory and error mapping.

Error contract:

* unknown / foreign business, idea, post -> 404 (no existence leak)
* invalid status transition (incl. approving a deterministically non-compliant
  post) -> 409 with ``current_status``
* unknown network, empty edit text -> 422
* any Nebius failure -> 502 "Content generation failed. Please try again."
  (the raw provider message is never exposed)
* missing, malformed, unknown, wrong or revoked token -> 401 (always the same body)
* valid token used outside its label's scope -> 403
* valid token of another business -> 404 (same as an unknown business)
* hourly capture/generation budget used up -> 429 with ``Retry-After``
* every error body also carries a stable machine-readable ``code`` (``unauthorized``, ``forbidden``,
  ``not_found``, ``conflict``, ``rate_limited``, ``override_not_allowed``, ``ai_unavailable``,
  ``validation``) so a client can translate it instead of showing English backend text
* research added to an idea: 404 (idea or capture of another business), 409 (idea no longer new),
  422 ``research_not_eligible`` with a ``reason`` (``photo``, ``search_query``, ``not_business``, ``already_attached``)
* photos: 413 ``photo_too_large``, 422 ``photo_not_accepted``, ``photo_invalid``, ``note_too_long``,
  ``photo_needs_note``
* invalid input -> 422 with ``loc`` and ``msg`` only: the submitted value is never echoed,
  so a capture's content cannot leak into an error body or a log
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contentbu.api.deps import ComponentFactory, nebius_component_factory
from contentbu.api.routes import PhotoTooLargeError, devices_router, extension_router, router
from contentbu.api.uploads import MULTIPART_OVERHEAD, TOO_LARGE_BODY, UploadLimit
from contentbu.media.images import InvalidPhotoError
from contentbu.media.store import check_photo_store
from contentbu.services.research import ResearchNotEligibleError
from contentbu.services.photo_capture import NoteTooLongError, PhotoNeedsNoteError, PhotoNotAcceptedError
from contentbu.auth.errors import AuthenticationError, ForbiddenError, RateLimitExceeded
from contentbu.components.nebius import NebiusError
from contentbu.limits import AppLimits
from contentbu.logging_redaction import AccessLog, configure_logging, install_log_redaction
from contentbu.config import get_settings
from contentbu.mcp_server.gateway import McpGateway
from contentbu.mcp_server.server import build_server
from contentbu.posted_link import InvalidPostedLinkError
from contentbu.origin import CaptureTooLargeError, InvalidOriginError, OverrideNotAllowedError
from contentbu.repository import NotFoundError
from contentbu.services import (
    EmptyPostTextError,
    InvalidTransitionError,
    UnknownLanguageError,
    UnknownNetworkError,
)
from contentbu.style.capabilities import InvalidLanguagesError
from contentbu.style.loader import UnknownStylePackError

NEBIUS_FAILURE_MESSAGE = "Content generation failed. Please try again."


def _json(status_code: int, **body: object) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body)


LOCALHOST_HOSTS = ["127.0.0.1:*", "localhost:*", "[::1]:*"]


def mcp_transport_security(hosts: tuple[str, ...]) -> TransportSecuritySettings:
    """Host check of the MCP SDK from ``MCP_ALLOWED_HOSTS``.

    Empty: localhost only. ``*``: no host check (a throwaway quick tunnel, whose name changes
    on every run; the secret path still authenticates). Otherwise exactly the listed public
    names, with and without a port. Browsers' ``Origin`` headers are never allowed: the
    connectors call from a server.
    """
    if "*" in hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    allowed = list(LOCALHOST_HOSTS) if not hosts else [h for name in hosts for h in (name, f"{name}:*")]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=allowed, allowed_origins=[]
    )


def create_app(
    session_factory: async_sessionmaker[AsyncSession],
    component_factory: ComponentFactory = nebius_component_factory,
    apps_dir: Path | str | None = None,
    limits: AppLimits | None = None,
) -> FastAPI:
    install_log_redaction()
    limits = limits or AppLimits()
    check_photo_store(limits.photo_store)  # an unknown store fails at startup
    # Stateless + JSON: no session affinity needed on Cloud Run, and every request carries
    # its own authentication (the gateway below).
    mcp_server = build_server()
    mcp_asgi = mcp_server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        streamable_http_path="/mcp",
        transport_security=mcp_transport_security(limits.mcp_allowed_hosts),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # The SDK requires its session manager to run for the app's lifetime.
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(title="ContentBu", lifespan=lifespan)
    app.state.session_factory = session_factory
    app.state.component_factory = component_factory
    app.state.apps_dir = apps_dir
    app.state.limits = limits
    app.include_router(router)
    app.include_router(extension_router)
    app.include_router(devices_router)
    # Authenticates /mcp before any MCP parsing (innermost of the middlewares).
    app.add_middleware(McpGateway, mcp_asgi=mcp_asgi, fastapi_app=app)

    if app.state.limits.cors_allowed_origins:
        # Bearer tokens need no cookies, so credentials stay off and "*" is never combined
        # with them. An empty setting adds no CORS middleware: no cross-origin access.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(app.state.limits.cors_allowed_origins),
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type"],
            allow_credentials=False,
        )

    # Refuses an oversized photo upload before anything parses it or authenticates (413).
    app.add_middleware(UploadLimit, max_bytes=limits.photo_max_bytes + MULTIPART_OVERHEAD)
    # Outermost: logs method, redacted path, status and duration, nothing else.
    app.add_middleware(AccessLog)

    @app.exception_handler(AuthenticationError)
    async def _unauthorized(_: Request, exc: AuthenticationError) -> JSONResponse:
        res = _json(401, detail=str(exc), code="unauthorized")
        res.headers["WWW-Authenticate"] = "Bearer"
        return res

    @app.exception_handler(ForbiddenError)
    async def _forbidden(_: Request, exc: ForbiddenError) -> JSONResponse:
        return _json(403, detail=str(exc), code="forbidden")

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(_: Request, exc: RateLimitExceeded) -> JSONResponse:
        res = _json(
            429,
            detail=exc.message,
            code="rate_limited",
            limit=exc.plural,
            retry_after_s=exc.retry_after_s,
        )
        res.headers["Retry-After"] = str(exc.retry_after_s)
        return res

    @app.exception_handler(RequestValidationError)
    async def _invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default body echoes each rejected ``input``: for a long capture that
        # would copy the owner's content into the error. Report where and why only.
        errors = [
            {"loc": [str(part) for part in e.get("loc", ())], "msg": str(e.get("msg", ""))}
            for e in exc.errors()
        ]
        return _json(422, detail=errors, code="validation")

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _json(404, detail="Not found", code="not_found")

    @app.exception_handler(InvalidTransitionError)
    async def _conflict(_: Request, exc: InvalidTransitionError) -> JSONResponse:
        return _json(409, detail=str(exc), code="conflict", current_status=exc.current_status)

    @app.exception_handler(UnknownNetworkError)
    async def _bad_network(_: Request, exc: UnknownNetworkError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(UnknownLanguageError)
    async def _bad_language(_: Request, exc: UnknownLanguageError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(InvalidLanguagesError)
    async def _bad_languages(_: Request, exc: InvalidLanguagesError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(EmptyPostTextError)
    async def _empty(_: Request, exc: EmptyPostTextError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(InvalidPostedLinkError)
    async def _bad_posted_link(_: Request, exc: InvalidPostedLinkError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(InvalidOriginError)
    async def _bad_origin(_: Request, exc: InvalidOriginError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(CaptureTooLargeError)
    async def _too_large(_: Request, exc: CaptureTooLargeError) -> JSONResponse:
        return _json(422, detail=str(exc), code="validation")

    @app.exception_handler(OverrideNotAllowedError)
    async def _no_override(_: Request, exc: OverrideNotAllowedError) -> JSONResponse:
        return _json(422, detail=str(exc), code="override_not_allowed")

    @app.exception_handler(PhotoTooLargeError)
    async def _photo_too_large(_: Request, exc: PhotoTooLargeError) -> JSONResponse:
        return _json(413, **TOO_LARGE_BODY)

    @app.exception_handler(PhotoNotAcceptedError)
    async def _photo_not_accepted(_: Request, exc: PhotoNotAcceptedError) -> JSONResponse:
        return _json(422, detail=str(exc), code="photo_not_accepted")

    @app.exception_handler(InvalidPhotoError)
    async def _photo_invalid(_: Request, exc: InvalidPhotoError) -> JSONResponse:
        return _json(422, detail=str(exc), code="photo_invalid")

    @app.exception_handler(NoteTooLongError)
    async def _note_too_long(_: Request, exc: NoteTooLongError) -> JSONResponse:
        return _json(422, detail=str(exc), code="note_too_long", max_chars=exc.max_chars)

    @app.exception_handler(PhotoNeedsNoteError)
    async def _photo_needs_note(_: Request, exc: PhotoNeedsNoteError) -> JSONResponse:
        return _json(422, detail=str(exc), code="photo_needs_note")

    @app.exception_handler(ResearchNotEligibleError)
    async def _research_not_eligible(_: Request, exc: ResearchNotEligibleError) -> JSONResponse:
        return _json(422, detail=str(exc), code="research_not_eligible", reason=exc.reason)

    @app.exception_handler(UnknownStylePackError)
    async def _bad_pack(_: Request, exc: UnknownStylePackError) -> JSONResponse:
        return _json(500, detail="The business's style pack is unavailable.", code="style_pack_unavailable")

    @app.exception_handler(NebiusError)
    async def _nebius(_: Request, exc: NebiusError) -> JSONResponse:
        return _json(502, detail=NEBIUS_FAILURE_MESSAGE, code="ai_unavailable")

    return app


def create_default_app() -> FastAPI:
    """Production entry point: ``uvicorn contentbu.api.app:create_default_app --factory``."""
    configure_logging()  # redaction on, our access log on, uvicorn's access log off
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    return create_app(
        async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False),
        limits=AppLimits.from_settings(settings),
    )


__all__ = ["NEBIUS_FAILURE_MESSAGE", "create_app", "mcp_transport_security", "create_default_app"]
