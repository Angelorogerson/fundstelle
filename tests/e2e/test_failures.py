"""What a visitor sees if a question cannot be answered at all (09, section 3)."""

import re

from playwright.sync_api import Page, expect

from tests.e2e.actions import (
    WITH_ANSWER,
    HeldQuestion,
    answer_from,
    ask,
    ask_until_limited,
    expect_whole_page,
    heading,
)

REQUEST_ID = re.compile(r"Der Dienst ist gerade gestört\. Anfragekennung: [A-Za-z0-9_-]{8,64}$")
WAIT = re.compile(r"^Zu viele Fragen in kurzer Zeit\. Bitte warte (1 Sekunde|\d+ Sekunden)\.$")


def test_rejected_question_can_be_corrected(page: Page) -> None:
    page.goto("/")
    ask(page, "Warum?")
    field = page.get_by_label("Deine Frage")
    expect(page.get_by_text("Bitte stelle eine Frage mit 8 bis 500 Zeichen.")).to_be_visible()
    expect(field).to_have_attribute("aria-invalid", "true")
    expect(field).to_have_accessible_description(
        re.compile(r"^Bitte stelle eine Frage mit 8 bis 500 Zeichen\.")
    )
    expect(field).to_have_value("Warum?")
    expect(field).to_be_focused()

    ask(page, WITH_ANSWER)
    expect(heading(page, "Antwort")).to_be_visible()
    expect(page.get_by_text("Bitte stelle eine Frage mit")).to_have_count(0)


def test_too_many_questions(page: Page, public_url: str) -> None:
    page.goto(public_url)
    ask_until_limited(page)
    expect(page.get_by_text(WAIT)).to_be_visible()


def test_unreachable_service(page: Page) -> None:
    message = page.get_by_text(
        "Fundstelle ist gerade nicht erreichbar. Bitte versuche es gleich noch einmal."
    )
    page.goto("/")
    expect(message).to_be_hidden()
    page.route("**/ask", lambda route: route.abort())
    ask(page, WITH_ANSWER)
    expect(message).to_be_focused()
    expect(page.get_by_text("Suche Fundstellen …")).to_be_hidden()

    page.unroute("**/ask")
    ask(page, WITH_ANSWER)
    expect(heading(page, "Antwort")).to_be_visible()
    expect(message).to_be_hidden()


def test_page_while_the_database_is_down(page: Page, broken_url: str) -> None:
    response = page.goto(broken_url)
    assert response is not None and response.status == 503
    expect(heading(page, "Störung")).to_be_visible()
    expect(page.get_by_text(REQUEST_ID)).to_be_visible()
    expect_whole_page(page)


def test_question_while_the_database_is_down(page: Page, broken_url: str) -> None:
    page.goto("/")
    answer_from(page, broken_url)
    ask(page, WITH_ANSWER)
    expect(heading(page, "Störung")).to_be_focused()
    expect(page.locator("#answer").get_by_text(REQUEST_ID)).to_be_visible()
    expect(page.get_by_label("Deine Frage")).to_have_value(WITH_ANSWER)
    expect(page.get_by_label("Deine Frage")).to_be_enabled()


def test_unknown_section(page: Page) -> None:
    response = page.goto("/sections/rpo-2026:§999")
    assert response is not None and response.status == 404
    expect(heading(page, "Abschnitt nicht gefunden")).to_be_visible()
    page.get_by_role("link", name="Zur Startseite").click()
    expect(page.get_by_label("Deine Frage")).to_be_visible()


def test_service_that_wakes_up(page: Page, public_url: str) -> None:
    waking = page.get_by_text("Der kostenlose Dienst ist gerade aufgewacht.")
    page.clock.install()
    page.goto(public_url)
    HeldQuestion(page)
    ask(page, WITH_ANSWER)
    expect(page.get_by_text("Suche Fundstellen …")).to_be_visible()
    expect(waking).to_be_hidden()
    page.clock.fast_forward(10_000)
    expect(waking).to_be_visible()
