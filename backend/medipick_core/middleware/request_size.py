"""
MediPick Core — Request Size Limiting Middleware (shared by both backends)
Enforces strict body size limits across endpoints to protect against DoS attacks.
"""
from __future__ import annotations

import json
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

# 12 MB for uploads, 2 MB for JSON / regular endpoints
MAX_UPLOAD_SIZE = 12 * 1024 * 1024
MAX_JSON_SIZE = 2 * 1024 * 1024


class MaxBodySizeMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_length_header = headers.get("content-length")
        path = scope.get("path", "")

        is_upload = "/uploads" in path or "/check-clarity" in path
        max_bytes = MAX_UPLOAD_SIZE if is_upload else MAX_JSON_SIZE

        if content_length_header:
            try:
                content_length = int(content_length_header)
                if content_length > max_bytes:
                    limit_mb = max_bytes // (1024 * 1024)
                    body = json.dumps({
                        "success": False,
                        "error": "REQUEST_ENTITY_TOO_LARGE",
                        "message": f"Request body is too large. Maximum allowed size is {limit_mb} MB.",
                        "statusCode": 413,
                    }).encode("utf-8")
                    await send({
                        "type": "http.response.start",
                        "status": 413,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("latin-1")),
                        ],
                    })
                    await send({
                        "type": "http.response.body",
                        "body": body,
                    })
                    return
            except ValueError:
                pass

        # Also guard chunked streams with a counting receive wrapper
        bytes_received = 0

        async def counting_receive():
            nonlocal bytes_received
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                bytes_received += len(chunk)
                if bytes_received > max_bytes:
                    limit_mb = max_bytes // (1024 * 1024)
                    body = json.dumps({
                        "success": False,
                        "error": "REQUEST_ENTITY_TOO_LARGE",
                        "message": f"Request body is too large. Maximum allowed size is {limit_mb} MB.",
                        "statusCode": 413,
                    }).encode("utf-8")
                    await send({
                        "type": "http.response.start",
                        "status": 413,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("latin-1")),
                        ],
                    })
                    await send({
                        "type": "http.response.body",
                        "body": body,
                    })
                    raise RuntimeError("Request body exceeded maximum allowed limit.")
            return message

        try:
            await self.app(scope, counting_receive, send)
        except RuntimeError as e:
            if "Request body exceeded maximum allowed limit" in str(e):
                return
            raise
