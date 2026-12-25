"""T-S-06: every kind of response carries the headers, not only the pages that work."""

from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from fundstelle.config import Environment
from tests.web.stand_ins import HTMX, QUESTION, Site

CROSS_SITE = {"Sec-Fetch-Site": "cross-site"}
FORM = {"data": {"question": QUESTION}}
REPORT = {"data": {"request_id": "c0ffee12", "reason": "wrong"}}
RESPONSES: list[tuple[int, str, str, dict[str, Any]]] = [
    (200, "GET", "/", {}),
    (200, "POST", "/ask", FORM),
    (200, "POST", "/ask", FORM | {"headers": HTMX}),
    (200, "GET", "/search?q=Frist", {}),
    (200, "GET", "/sections/rpo-2026:%C2%A723.1", {}),
    (200, "GET", "/impressum", {}),
    (200, "GET", "/datenschutz", {}),
    (200, "GET", "/nutzungshinweise", {}),
    (200, "POST", "/reports", REPORT),
    (403, "POST", "/reports", REPORT | {"headers": CROSS_SITE}),
    (422, "POST", "/reports", {}),
    (200, "GET", "/static/app.js", {}),
    (200, "GET", "/openapi.json", {}),
    (200, "GET", "/health", {}),
    (403, "POST", "/ask", FORM | {"headers": CROSS_SITE}),
    (404, "GET", "/nothing", {}),
    (404, "GET", "/static/nothing", {}),
    (404, "GET", "/api/v1/nothing", {}),
    (405, "GET", "/ask", {}),
    (405, "OPTIONS", "/api/v1/ask", {}),
    (413, "POST", "/ask", {"data": {"question": "x" * 70_000}}),
    (415, "POST", "/api/v1/ask", {"content": b"x"}),
    (422, "GET", "/search?q=", {}),
    (422, "POST", "/api/v1/ask", {"json": {}}),
]


def check(response: Any, status: int) -> None:
    assert response.status_code == status
    headers = response.headers
    policy = dict(part.split(" ", 1) for part in headers["content-security-policy"].split("; "))
    assert policy["default-src"] == policy["script-src"] == policy["style-src"] == "'self'"
    # `frame-ancestors` replaces X-Frame-Options against clickjacking.
    assert policy["frame-ancestors"] == "'none'"
    assert policy["base-uri"] == policy["form-action"] == "'self'"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert headers["strict-transport-security"] == "max-age=31536000"
    assert not {"set-cookie", "server", "x-powered-by"} & headers.keys()
    assert not [name for name in headers if name.startswith("access-control-")]


@pytest.fixture(scope="module")
def site() -> Site:
    return Site(env=Environment.PRODUCTION, rate_limit_per_min=1000)


@pytest.mark.parametrize(("status", "method", "path", "options"), RESPONSES)
def test_headers(site: Site, status: int, method: str, path: str, options: dict[str, Any]) -> None:
    response = site.client.request(method, path, **options)
    check(response, status)
    if response.headers["content-type"].startswith("text/html"):
        # The same address gives a page or a fragment; a cache must not mix them up.
        assert response.headers["vary"] == "HX-Request"


@pytest.mark.parametrize("path", ["/ask", "/api/v1/ask"])
@pytest.mark.parametrize(
    ("error", "status"), [(RuntimeError(), 500), (OperationalError("", {}, Exception()), 503)]
)
def test_headers_of_failures(path: str, error: Exception, status: int) -> None:
    options: dict[str, Any] = FORM if path == "/ask" else {"json": {"question": QUESTION}}
    site = Site(error, env=Environment.PRODUCTION)
    check(site.client.post(path, **options), status)


@pytest.mark.parametrize("path", ["/search?q=Frist", "/api/v1/search?q="])
def test_headers_of_the_rate_limit(path: str) -> None:
    site = Site(env=Environment.PRODUCTION, rate_limit_per_min=1)
    site.client.get(path)
    check(site.client.get(path), 429)
