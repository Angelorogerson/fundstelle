"""Request id and one log line for every request."""

import logging
import re
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fundstelle.api.logs import REQUEST_ID

_LOG = logging.getLogger(__name__)
_VALID_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


class RequestContext:
    """Outermost layer. Sets `request.state.request_id` and `request.state.log`.

    What a route puts into the dictionary `log` appears in the line of its request.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = perf_counter()
        given = Headers(scope=scope).get("x-request-id", "")
        request_id = given if _VALID_ID.fullmatch(given) else uuid4().hex
        fields: dict[str, object] = {}
        scope.setdefault("state", {}).update(request_id=request_id, log=fields)
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        token = REQUEST_ID.set(request_id)
        try:
            await self._app(scope, receive, send_with_id)
        finally:
            line = {
                "method": scope["method"],
                # Without the query string, because it holds the question of a search.
                "path": scope["path"],
                "status": status,
                "duration_ms": round((perf_counter() - started) * 1000),
                **fields,
            }
            _LOG.info("request", extra={"fields": line})
            REQUEST_ID.reset(token)
