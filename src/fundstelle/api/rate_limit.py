"""Rate limit for everything that searches or calls the language model (08, section 8)."""

import hashlib
import hmac
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from ipaddress import IPv4Address, IPv6Address, ip_address
from threading import Lock
from typing import Protocol

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from fundstelle.api.problems import RATE_LIMITED, problem_response

LIMITED = frozenset(
    {
        ("POST", "/api/v1/ask"),
        ("GET", "/api/v1/search"),
        ("POST", "/api/v1/reports"),
        ("POST", "/ask"),
        ("GET", "/search"),
        ("POST", "/reports"),
    }
)
_WINDOW_SECONDS = 60


class RateCounter(Protocol):
    """Called from a worker thread, so an implementation may use the database."""

    def hit(self, client: str, window_start: datetime) -> int:
        """Count one request and return the number of requests in this window."""
        ...


class MemoryRateCounter:
    """Forgets everything at a restart and, for privacy, at the start of each window."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._window: datetime | None = None
        self._requests: Counter[str] = Counter()

    def hit(self, client: str, window_start: datetime) -> int:
        with self._lock:
            if window_start != self._window:
                self._window = window_start
                self._requests.clear()
            self._requests[client] += 1
            return self._requests[client]


class RateLimit:
    """A fixed window of one minute per client, shared by all paths in `LIMITED`."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        counter: RateCounter,
        per_minute: int,
        secret: bytes,
        behind_proxy: bool,
        now: Callable[[], datetime],
    ) -> None:
        self._app = app
        self._counter = counter
        self._per_minute = per_minute
        self._secret = secret
        self._behind_proxy = behind_proxy
        self._now = now

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (scope["method"], scope["path"]) not in LIMITED:
            await self._app(scope, receive, send)
            return
        request = Request(scope)
        now = self._now().astimezone(UTC)
        address = client_address(request, behind_proxy=self._behind_proxy)
        client = pseudonym(address, now.date(), self._secret)
        window_start = now.replace(second=0, microsecond=0)
        requests = await run_in_threadpool(self._counter.hit, client, window_start)
        if requests <= self._per_minute:
            await self._app(scope, receive, send)
            return
        wait = _WINDOW_SECONDS - now.second
        seconds = "1 Sekunde" if wait == 1 else f"{wait} Sekunden"
        response = problem_response(
            request,
            RATE_LIMITED,
            detail=f"{RATE_LIMITED.detail} Bitte warte {seconds}.",
            headers={"Retry-After": str(wait)},
        )
        await response(scope, receive, send)


def client_address(request: Request, *, behind_proxy: bool) -> str:
    """The address to count, taken from headers only behind the proxy of Render.

    The first entry of `X-Forwarded-For` is the client, but Cloudflare in front of Render only
    appends to this header, so a client can put anything there. `CF-Connecting-IP` is set by
    Cloudflare itself and therefore preferred.
    """
    if behind_proxy:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0]
        address = request.headers.get("cf-connecting-ip", "").strip() or forwarded.strip()
        if address:
            return _network(address)
    return _network(request.client.host) if request.client else ""


def _network(address: str) -> str:
    """One connection usually owns 2^64 addresses of IPv6, so these count as one client."""
    try:
        parsed: IPv4Address | IPv6Address | None = ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, IPv6Address):
        parsed = parsed.ipv4_mapped or IPv6Address(int(parsed) >> 64 << 64)
    return str(parsed)


def pseudonym(address: str, day: date, secret: bytes) -> str:
    """HMAC of address and date: the days cannot be linked, the address cannot be read."""
    return hmac.new(secret, f"{address}|{day.isoformat()}".encode(), hashlib.sha256).hexdigest()
