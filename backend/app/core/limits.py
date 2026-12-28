"""Refuses oversized requests, and keeps what people typed (passwords included) out of error answers."""
from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MAX_BODY_BYTES = 1024 * 1024  # the app only takes forms; the largest real one is a few kilobytes
TOO_LARGE = "Request is too large"


class BodyLimit:
    """ASGI middleware: refuse by the declared size, or while reading when no size was declared."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > MAX_BODY_BYTES:
            return await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
        read = 0

        async def counted():
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > MAX_BODY_BYTES:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)


async def refused_form(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """What is wrong with which field, without the value that was sent."""
    return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]}, status_code=422)
