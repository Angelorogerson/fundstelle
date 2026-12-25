"""T-A-11: one format for all errors, and pages instead of JSON for people."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from tests.api.standins import QUESTION, FakeAsk, FakeDocuments, FakeSearch

SECRET = "internal-host.example"
DOWN = OperationalError("SELECT 1", {"q": QUESTION}, Exception(f"no route to {SECRET}"))
ASK = "/api/v1/ask"


@pytest.fixture
def broken(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(
        ask=FakeAsk(RuntimeError(f"{SECRET}: {QUESTION}")),
        search=FakeSearch(error=DOWN),
        documents=FakeDocuments(error=PoolTimeoutError(SECRET)),
    )


@pytest.mark.parametrize(
    ("method", "path", "options", "status", "name", "title"),
    [
        ("GET", "/api/v1/nothing", {}, 404, "not_found", "Nicht gefunden"),
        ("GET", "/nothing", {}, 404, "not_found", "Nicht gefunden"),
        ("GET", ASK, {}, 405, "method_not_allowed", "Methode nicht erlaubt"),
        ("POST", ASK, {"data": {"a": 1}}, 415, "unsupported_media_type", "Falscher Inhaltstyp"),
        ("POST", ASK, {"json": {}}, 422, "validation_error", "Ungültige Eingabe"),
        ("POST", ASK, {"json": {"question": QUESTION}}, 500, "internal_error", "Interner Fehler"),
        (
            "GET",
            "/api/v1/search?q=Frist",
            {},
            503,
            "service_unavailable",
            "Dienst nicht verfügbar",
        ),
        ("GET", "/api/v1/documents", {}, 503, "service_unavailable", "Dienst nicht verfügbar"),
    ],
)
def test_problem_details(
    broken: TestClient,
    method: str,
    path: str,
    options: dict[str, object],
    status: int,
    name: str,
    title: str,
) -> None:
    response = broken.request(method, path, headers={"X-Request-ID": "c0ffee12"}, **options)
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert list(body)[:5] == ["type", "title", "status", "detail", "request_id"]
    assert body["type"] == f"https://angelorogerson.github.io/fundstelle/problems/{name}"
    assert (body["title"], body["status"], body["request_id"]) == (title, status, "c0ffee12")
    assert body["detail"]
    for internal in (SECRET, "Traceback", "SELECT", "Error"):
        assert internal not in response.text


def test_method_not_allowed_names_the_allowed_one(client: TestClient) -> None:
    assert client.get(ASK).headers["allow"] == "POST"


@pytest.fixture
def pages(make_app: Callable[..., FastAPI]) -> FastAPI:
    """An application with pages as `web.routes.install` will add them."""
    app = make_app(documents=FakeDocuments(error=DOWN))

    def html_error(request: Request, status: int, title: str, detail: str) -> HTMLResponse:
        text = f"<h1>{title}</h1><p>{detail}</p><p>{request.state.request_id}</p>"
        return HTMLResponse(text, status)

    @app.get("/sections/{section_id}")
    def section(section_id: str) -> None:
        raise HTTPException(404, "Diesen Paragrafen gibt es nicht.")

    @app.get("/broken")
    def broken() -> None:
        raise RuntimeError(SECRET)

    app.state.html_error = html_error
    return app


def test_people_see_a_page(pages: FastAPI) -> None:
    client = TestClient(pages, headers={"X-Request-ID": "c0ffee12"})
    for path, status, text in (
        ("/nothing", 404, "<h1>Nicht gefunden</h1><p>Diese Adresse gibt es nicht."),
        ("/sections/x", 404, "<p>Diesen Paragrafen gibt es nicht.</p><p>c0ffee12</p>"),
        ("/broken", 500, "<h1>Interner Fehler</h1>"),
    ):
        response = client.get(path)
        assert response.status_code == status
        assert response.headers["content-type"].startswith("text/html")
        assert text in response.text
        assert SECRET not in response.text


def test_machines_still_get_json(pages: FastAPI) -> None:
    client = TestClient(pages)
    for path in ("/api/v1/nothing", "/api/v1/documents", "/ready"):
        assert client.get(path).headers["content-type"] == "application/problem+json"


def test_broken_error_page_falls_back_to_json(pages: FastAPI) -> None:
    pages.state.html_error = lambda *_: 1 / 0
    response = TestClient(pages).get("/nothing")
    assert response.status_code == 404
    assert response.json()["title"] == "Nicht gefunden"
