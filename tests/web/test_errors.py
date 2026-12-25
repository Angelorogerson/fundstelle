"""Errors of the whole service appear as a page or a fragment (09, section 3)."""

import pytest
from fastapi import Request, Response

from fundstelle.services.container import Services
from tests.web.page import Element
from tests.web.stand_ins import HTMX, Site

DETAIL = "Zu viele Fragen in kurzer Zeit. Bitte warte 42 Sekunden."


class NoServices:
    """Any use fails, as it does while the database is down."""

    def __getattr__(self, name: str) -> Services:
        raise AssertionError(name)


def shown(status: int, title: str, detail: str, **options: object) -> Element:
    site = Site()

    @site.app.get("/broken")
    def broken(request: Request) -> Response:
        response = site.app.state.html_error(request, status, title, detail)
        assert isinstance(response, Response)
        return response

    site.app.state.services = NoServices()
    return site.get("/broken", status=status, **options)


def test_message_of_the_api_is_shown() -> None:
    page = shown(429, "Zu viele Anfragen", DETAIL)
    assert page.one("title").text == "Zu viele Anfragen – Fundstelle"
    assert page.one("main").one("h2").text == "Zu viele Anfragen"
    assert DETAIL in page.text
    assert page.one("main").one("a", href="/").text == "Zur Startseite"


@pytest.mark.parametrize("status", [500, 503])
def test_failure_names_only_the_request_id(status: int) -> None:
    page = shown(status, "Internal Server Error", "psycopg.OperationalError")
    assert "Der Dienst ist gerade gestört. Anfragekennung: c0ffee12" in page.text
    assert "psycopg" not in page.text
    assert "Internal" not in page.text


def test_fragment_for_htmx() -> None:
    fragment = shown(429, "Zu viele Anfragen", DETAIL, headers=HTMX)
    assert not fragment.all("html")
    assert fragment.one("div", role="alert").one("p").text == DETAIL


def test_message_is_escaped() -> None:
    page = shown(404, "<b>Titel</b>", "<script>alert(1)</script>")
    assert "<script>alert(1)</script>" in page.one("main").text
