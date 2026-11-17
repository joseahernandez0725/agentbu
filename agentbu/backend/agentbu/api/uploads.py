"""``UploadLimit``: refuse an oversized upload before the framework parses it, and before authentication.

FastAPI reads a multipart form before it resolves a route's dependencies, so without this middleware a large
unauthenticated body would be parsed first. For the upload routes (``POST`` to a path matching ``pattern``):

* a ``Content-Length`` above ``max_bytes`` answers ``413`` at once, without reading the body;
* a body without a length (chunked) is read up to ``max_bytes``; one byte more answers ``413``. A body within
  the cap is replayed to the app unchanged.

Every other request passes through untouched.
"""
from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

PHOTO_UPLOAD_PATH = re.compile(r"^/api/businesses/[^/]+/captures/photo/?$")
# Room for the multipart boundaries and the note around the photo itself.
MULTIPART_OVERHEAD = 64 * 1024
TOO_LARGE_BODY = {"detail": "That photo is too large to upload.", "code": "photo_too_large"}


class UploadLimit:
    def __init__(self, app: ASGIApp, *, max_bytes: int, pattern: re.Pattern[str] = PHOTO_UPLOAD_PATH) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.pattern = pattern

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or not self.pattern.match(scope["path"]):
            await self.app(scope, receive, send)
            return
        length = _content_length(scope)
        if length is not None:
            if length > self.max_bytes:
                await _too_large(send)
                return
            await self.app(scope, receive, send)
            return
        # No declared length: read up to the cap, then replay.
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            size += len(body)
            if size > self.max_bytes:
                await _too_large(send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", ()):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _too_large(send: Send) -> None:
    body = json.dumps(TOO_LARGE_BODY).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


__all__ = ["MULTIPART_OVERHEAD", "PHOTO_UPLOAD_PATH", "TOO_LARGE_BODY", "UploadLimit"]
