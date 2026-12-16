"""Authentication and bounded request bodies before JSON parsing."""
import asyncio
import secrets
from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from starlette.responses import JSONResponse
from app.config import get_settings

access_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def authenticate(candidate: str | None) -> None:
    configured = get_settings().api_access_key.get_secret_value()
    if len(configured) < 32:
        raise HTTPException(503, "API access is not configured.")
    if candidate is None or not secrets.compare_digest(
        candidate.encode("utf-8"), configured.encode("utf-8")
    ):
        raise HTTPException(401, "Invalid API key.")

async def require_access(candidate: str | None = Security(access_header)) -> None:
    authenticate(candidate)

class RequestGuard:
    """Reject unauthorized requests and oversized bodies, including chunked input."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        if scope["path"].rstrip("/") in {"/chat", "/metrics", "/cache/stats"}:
            try:
                authenticate(headers.get(b"x-api-key", b"").decode("latin-1"))
            except HTTPException as exc:
                return await JSONResponse({"detail": exc.detail}, exc.status_code)(scope, receive, send)
        limit = get_settings().max_request_bytes
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid Content-Length."}, 400)(scope, receive, send)
        if declared < 0 or declared > limit:
            return await JSONResponse({"detail": "Request body too large."}, 413)(scope, receive, send)
        chunks = []
        size = 0
        try:
            async with asyncio.timeout(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    size += len(chunk)
                    if size > limit:
                        return await JSONResponse({"detail": "Request body too large."}, 413)(scope, receive, send)
                    chunks.append(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            return await JSONResponse({"detail": "Request body timed out."}, 408)(scope, receive, send)
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, send)
