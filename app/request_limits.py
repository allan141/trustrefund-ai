"""Bound request bodies before framework parsing, including chunked bodies."""

from starlette.responses import JSONResponse


class BodyLimit:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(chunk) > self.max_bytes - len(body):
                await JSONResponse({"detail": "Request body too large."}, status_code=413)(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body"):
                break

        async def replay():
            if body is None:
                return await receive()
            return take_body()

        def take_body():
            nonlocal body
            content = bytes(body)
            body = None
            return {"type": "http.request", "body": content}

        await self.app(scope, replay, send)
