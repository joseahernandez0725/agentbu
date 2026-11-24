"""FastAPI application factory of the base, and the error mapping every app shares.

Error contract of the base:

* missing, malformed, unknown, wrong or revoked token -> 401 (always the same body)
* valid token used outside its label's scope -> 403
* unknown / foreign business -> 404 (no existence leak)
* hourly capture/generation budget used up -> 429 with ``Retry-After``
* any Nebius failure -> 502 "Content generation failed. Please try again." (the raw provider message is never
  exposed)
* every error body also carries a stable machine-readable ``code`` (``unauthorized``, ``forbidden``, ``not_found``,
  ``conflict``, ``rate_limited``, ``override_not_allowed``, ``ai_unavailable``, ``validation``) so a client can
  translate it instead of showing English backend text
* photos: 413 ``photo_too_large`` (from the upload limit), 422 ``photo_invalid``
* invalid input -> 422 with ``loc`` and ``msg`` only: the submitted value is never echoed, so a capture's content
  cannot leak into an error body or a log

An app adds its own handlers in its plugin (``agentbu.plugin``).
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.middleware.cors import CORSMiddleware

from agentbu.api.transactions import router as transactions_router
from agentbu.api.uploads import MULTIPART_OVERHEAD, UploadLimit
from agentbu.auth.errors import AuthenticationError, ForbiddenError, PublicClosedError, RateLimitExceeded
from agentbu.components.nebius import NebiusDailyLimitError, NebiusError
from agentbu.config import get_settings
from agentbu.limits import AppLimits
from agentbu.logging_redaction import AccessLog, configure_logging, install_log_redaction
from agentbu.media.images import InvalidPhotoError
from agentbu.media.store import check_photo_store
from agentbu.origin import CaptureTooLargeError, InvalidOriginError, OverrideNotAllowedError
from agentbu.plugin import AgentApp, AppContext, discover_plugins, plugin_limits
from agentbu.repository import NotFoundError
from agentbu.style.capabilities import InvalidLanguagesError
from agentbu.style.loader import UnknownStylePackError
from agentbu.tools.app_check import build_app_check_gate
from agentbu.tools.public import check_public_settings
from agentbu.transactions import DuplicateRowKey, InvalidTransactionError, PrivateDataInDescription, TransactionStoreError

NEBIUS_FAILURE_MESSAGE = "Content generation failed. Please try again."


def json_error(status_code: int, **body: object) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body)


_json = json_error


def create_app(
    session_factory: async_sessionmaker[AsyncSession],
    plugins: Sequence[AgentApp] = (),
    industries_dir: Path | str | None = None,
    limits: AppLimits | None = None,
) -> FastAPI:
    install_log_redaction()
    limits = limits or AppLimits()
    check_photo_store(limits.photo_store)  # an unknown store fails at startup

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for plugin in plugins:
                await stack.enter_async_context(plugin.lifespan(app))
            yield

    app = FastAPI(title="AgentBu", lifespan=lifespan)
    app.state.session_factory = session_factory
    app.state.industries_dir = industries_dir
    app.state.limits = limits

    # Plugins first: whatever they add as middleware is the innermost (for example an authentication gateway).
    ctx = AppContext(session_factory=session_factory, limits=limits, industries_dir=industries_dir)
    for plugin in plugins:
        plugin.register(app, ctx)

    # The base's own route: the rows of a business that its owner chose to send (business-data, task 8).
    app.include_router(transactions_router)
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

    @app.exception_handler(PublicClosedError)
    async def _public_closed(_: Request, exc: PublicClosedError) -> JSONResponse:
        return _json(503, detail=str(exc), code="public_closed")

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

    # Transactions: every answer is generic. It names no value, no row and no index, so a description cannot leak into an error body.
    @app.exception_handler(PrivateDataInDescription)
    async def _private_data(_: Request, exc: PrivateDataInDescription) -> JSONResponse:
        return _json(422, detail="A description holds private data.", code="private_data_in_description")

    @app.exception_handler(DuplicateRowKey)
    async def _duplicate_row_key(_: Request, exc: DuplicateRowKey) -> JSONResponse:
        return _json(422, detail="A row key is repeated.", code="duplicate_row_key")

    @app.exception_handler(InvalidTransactionError)
    async def _invalid_transaction(_: Request, exc: InvalidTransactionError) -> JSONResponse:
        return _json(422, detail="The rows are not valid.", code="validation")

    @app.exception_handler(TransactionStoreError)
    async def _transaction_store(_: Request, exc: TransactionStoreError) -> JSONResponse:
        return _json(500, detail="The rows could not be stored.", code="store_unavailable")

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _json(404, detail="Not found", code="not_found")

    @app.exception_handler(InvalidLanguagesError)
    async def _bad_languages(_: Request, exc: InvalidLanguagesError) -> JSONResponse:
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

    @app.exception_handler(InvalidPhotoError)
    async def _photo_invalid(_: Request, exc: InvalidPhotoError) -> JSONResponse:
        return _json(422, detail=str(exc), code="photo_invalid")

    @app.exception_handler(UnknownStylePackError)
    async def _bad_pack(_: Request, exc: UnknownStylePackError) -> JSONResponse:
        return _json(500, detail="The business's style pack is unavailable.", code="style_pack_unavailable")

    @app.exception_handler(NebiusDailyLimitError)
    async def _nebius_daily_limit(_: Request, exc: NebiusDailyLimitError) -> JSONResponse:
        return _json(503, detail=str(exc), code="daily_limit_reached")

    @app.exception_handler(NebiusError)
    async def _nebius(_: Request, exc: NebiusError) -> JSONResponse:
        return _json(502, detail=NEBIUS_FAILURE_MESSAGE, code="ai_unavailable")

    return app


def create_default_app() -> FastAPI:
    """Production entry point: ``uvicorn agentbu.api.app:create_default_app --factory``.

    Installed apps are found through the ``agentbu.apps`` entry-point group.
    """
    configure_logging()  # redaction on, our access log on, uvicorn's access log off
    settings = get_settings()
    check_public_settings(settings)  # PUBLIC_APP_CHECK=off only with a local database
    plugins = discover_plugins()
    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    app = create_app(
        async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False),
        plugins=plugins,
        limits=plugin_limits(plugins, settings),
    )
    # The App Check gate of public routes (None without FIREBASE_PROJECT_NUMBER: those routes stay closed).
    app.state.app_check_gate = build_app_check_gate(settings)
    return app


__all__ = ["NEBIUS_FAILURE_MESSAGE", "create_app", "create_default_app", "json_error"]
