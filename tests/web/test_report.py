"""Report an answer (US-23, 09). The part of T-E-09 that needs no browser."""

import pytest

from fundstelle.domain.answer import AbstainReason, Answer, ErrorCode
from fundstelle.domain.reports import ReportReason
from tests.web.stand_ins import ANSWERED, HTMX, QUESTION, Site, abstained, failed

THANKS = "Danke. Die Meldung enthält deine Frage nicht."


@pytest.mark.parametrize("answer", [ANSWERED, *map(abstained, AbstainReason)])
@pytest.mark.parametrize("headers", [None, HTMX])
def test_form_below_the_answer(answer: Answer, headers: dict[str, str] | None) -> None:
    details = Site(answer).ask(headers=headers).by_class("report")[0]
    assert "open" not in details.attrs
    assert details.one("summary").text == "Antwort melden"
    form = details.one("form", method="post", action="/reports", hx_post="/reports")
    assert form.one("input").attrs == {"type": "hidden", "name": "request_id", "value": "c0ffee12"}
    buttons = form.all("button", type="submit", name="reason")
    assert [button.text for button in buttons] == ["Falsch", "Veraltet", "Unklar", "Sonstiges"]
    assert [button.attrs["value"] for button in buttons] == list(ReportReason)
    # No free text and no question on its way back to the server.
    assert not form.all("textarea")
    assert QUESTION not in form.raw_text


def test_confirmation_goes_into_a_region_that_is_announced() -> None:
    details = Site().ask().by_class("report")[0]
    target = details.one("form").attrs["hx-target"]
    region = details.by_id(target.removeprefix("#"))
    # It must exist before its text changes, otherwise a screen reader stays silent.
    assert (region.attrs["role"], region.text) == ("status", "")


@pytest.mark.parametrize("code", ErrorCode)
def test_nothing_to_report_without_an_answer(code: ErrorCode) -> None:
    assert not Site(failed(code)).ask().by_class("report")


def test_start_page_offers_no_report() -> None:
    assert not Site().get("/").by_class("report")


@pytest.mark.parametrize("reason", ReportReason)
def test_page_without_javascript(reason: ReportReason) -> None:
    site = Site()
    page = site.report(request_id="c0ffee12", reason=reason)
    assert page.one("title").text == "Antwort gemeldet – Fundstelle"
    heading = page.one("main").one("h2")
    assert heading.text == "Antwort gemeldet"
    assert "autofocus" in heading.attrs
    assert THANKS in page.one("main").text
    assert site.reported.calls == [("c0ffee12", reason)]


def test_fragment_for_htmx() -> None:
    fragment = Site().report(request_id="c0ffee12", reason="wrong", headers=HTMX)
    assert fragment.text == THANKS
    assert not fragment.all("html")


@pytest.mark.parametrize("request_id", ["deadbeef", "a\0b"])
@pytest.mark.parametrize("headers", [None, HTMX])
def test_forgotten_answer(request_id: str, headers: dict[str, str] | None) -> None:
    page = Site().report(404, request_id=request_id, reason="wrong", headers=headers)
    assert page.one("div", role="alert").text == (
        "Meldung nicht möglich Diese Antwort ist nicht mehr bekannt."
        " Bitte stelle die Frage noch einmal und melde die neue Antwort."
    )
    assert bool(page.all("html")) is (headers is None)


@pytest.mark.parametrize(
    "data",
    [
        {"request_id": "c0ffee12", "reason": "Ich bin krank"},
        {"request_id": "c0ffee12", "reason": "wrong", "comment": "Ich bin krank"},
        {"request_id": "c0ffee12"},
        {"reason": "wrong"},
        {},
    ],
)
def test_anything_else_is_refused(data: dict[str, str]) -> None:
    site = Site()
    page = site.report(422, **data)
    assert "Ungültige Eingabe" in page.one("main").text
    assert "krank" not in page.text
    assert site.reported.calls == []


def test_reports_are_limited() -> None:
    site = Site()
    for _ in range(10):
        site.report(request_id="c0ffee12", reason="wrong", headers=HTMX)
    fragment = site.report(429, request_id="c0ffee12", reason="wrong", headers=HTMX)
    assert "Bitte warte" in fragment.one("div", role="alert").text
