from __future__ import annotations

import json
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestBodyLimitMiddleware:
    """ASGI middleware that rejects oversized HTTP request bodies with HTTP 413."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = None
            if declared_length is not None and declared_length > self.max_bytes:
                await self._send_too_large(send)
                return

        messages: list[Message] = []
        total_bytes = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                messages.append(message)
                break
            if message["type"] != "http.request":
                continue
            body = message.get("body", b"")
            total_bytes += len(body)
            if total_bytes > self.max_bytes:
                await self._send_too_large(send)
                return
            messages.append(message)
            if not message.get("more_body", False):
                break

        message_iter = iter(messages)

        async def replay_receive() -> Message:
            try:
                return next(message_iter)
            except StopIteration:
                return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _send_too_large(self, send: Send) -> None:
        payload = json.dumps(
            {
                "error": {
                    "code": "REQUEST_TOO_LARGE",
                    "message": (
                        "Request body exceeds the maximum allowed size of "
                        f"{self.max_bytes} bytes."
                    ),
                    "details": {"max_request_body_bytes": self.max_bytes},
                }
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})
