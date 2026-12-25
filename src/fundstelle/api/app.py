"""The HTTP application without pages.

Contract with `web.routes.install`, which adds the pages afterwards:

- `app.state.services` holds the `Services`.
- Middleware of this package sets `request.state.request_id`, adds the security headers
  and limits the rate of all routes that search, call the model or store a report. These
  include the pages `POST /ask`, `GET /search` and `POST /reports`.
- `request.state.log` is a dictionary. What a route puts into it, for example
  `answer_status`, appears in the log line of the request. Never the question.
- Error handlers of this package answer with problem details. For a path outside `/api/`
  they call `app.state.html_error(request, status, title, detail)` instead, if the pages
  have set it, so that a person never sees JSON or a raw error. `/health` and `/ready` are
  for machines and always answer with JSON. A German `detail` of an `HTTPException` is kept.
"""

import asyncio
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from starlette.middleware import Middleware

from fundstelle import __version__
from fundstelle.api import (
    logs,
    problems,
    routes_ask,
    routes_documents,
    routes_health,
    routes_reports,
    routes_search,
)
from fundstelle.api.body_limit import BodyLimit
from fundstelle.api.housekeeping import Housekeeping, repeat_daily
from fundstelle.api.rate_limit import MemoryRateCounter, RateCounter, RateLimit
from fundstelle.api.request_context import RequestContext
from fundstelle.api.security_headers import SecurityHeaders
from fundstelle.config import Environment
from fundstelle.services.container import Services


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    services: Services,
    *,
    rate_counter: RateCounter | None = None,
    now: Callable[[], datetime] = _utc_now,
    housekeeping: Housekeeping | None = None,
) -> FastAPI:
    """Build the API (08). Routes reach their services through `app.state.services`.

    `rate_counter` replaces the counter in memory, `now` the clock of the rate limit.
    `housekeeping` runs at the start and once a day.
    """
    settings = services.settings
    public = settings.env in {Environment.STAGING, Environment.PRODUCTION}
    # Without a configured secret (local only) a random one still protects the addresses.
    secret = settings.rate_limit_secret.get_secret_value().encode() or secrets.token_bytes(32)
    logs.configure(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # In the background: the first question must not wait for a sleeping database.
        task = asyncio.create_task(repeat_daily(housekeeping)) if housekeeping else None
        yield
        if task:
            task.cancel()

    app = FastAPI(
        title="Fundstelle",
        version=__version__,
        description="Antworten zu Prüfungsordnungen: mit Beleg oder gar nicht.",
        # Swagger UI needs inline scripts and styles, which the CSP forbids (12, section 4).
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
        # The framework would send `/search/` to an address built from the `Host` header.
        redirect_slashes=False,
        middleware=[  # the first one is the outermost
            Middleware(RequestContext),
            Middleware(SecurityHeaders, public=public),
            Middleware(problems.UnexpectedErrors),
            Middleware(
                RateLimit,
                counter=rate_counter or MemoryRateCounter(),
                per_minute=settings.rate_limit_per_min,
                secret=secret,
                behind_proxy=public,
                now=now,
            ),
            Middleware(BodyLimit),
        ],
    )
    app.state.services = services
    problems.install(app)
    for module in (routes_ask, routes_search, routes_documents, routes_health, routes_reports):
        app.include_router(module.router)
    return app
