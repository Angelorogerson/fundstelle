"""T-E-06: axe on every page and state, and the main flow with the keyboard only (NFA-12)."""

from collections.abc import Callable

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Locator, Page, expect

from tests.e2e.actions import (
    CITATION_NAME,
    CITED,
    DECLINED,
    EXPLANATION,
    HIGH_STAKES_EXAMPLE,
    HIGH_STAKES_TOPIC,
    TERM,
    WITH_ANSWER,
    WITH_INVENTED_CITATION,
    WITHOUT_RECORDING,
    HeldQuestion,
    answer_from,
    ask,
    ask_and_expect,
    ask_until_limited,
    heading,
    topic,
)

BLOCKING = {"serious", "critical"}
_MOST_TABS = 40


def expect_accessible(page: Page) -> None:
    violations = Axe().run(page).response["violations"]
    assert [
        f"{violation['id']} ({violation['impact']}): {node['html']} {node['failureSummary']}"
        for violation in violations
        if violation["impact"] in BLOCKING
        for node in violation["nodes"]
    ] == []


def open_situation(page: Page) -> None:
    page.goto("/")
    situation = topic(page, HIGH_STAKES_TOPIC)
    situation.locator("summary").click()
    expect(situation.get_by_role("button").first).to_be_visible()


def loading(page: Page) -> None:
    page.goto("/")
    HeldQuestion(page)
    ask(page, WITH_ANSWER)
    expect(page.get_by_text("Suche Fundstellen …")).to_be_visible()


def answer_with_everything_open(page: Page) -> None:
    ask_and_expect(page, HIGH_STAKES_EXAMPLE, "Antwort")
    page.get_by_text("Wie wurde gesucht?").click()
    expect(page.locator(".hits tbody tr").first).to_be_visible()
    page.locator(".statements").get_by_role("link", name="Fundstelle 1:").first.click()
    expect(page.get_by_role("article")).to_be_visible()


def explained_term(page: Page) -> None:
    ask_and_expect(page, HIGH_STAKES_EXAMPLE, "Antwort")
    page.get_by_role("button", name=TERM, exact=True).click()
    expect(page.get_by_role("group", name=EXPLANATION)).to_be_visible()


def reported_answer(page: Page) -> None:
    ask_and_expect(page, WITH_ANSWER, "Antwort")
    page.get_by_text("Antwort melden", exact=True).click()
    page.get_by_role("button", name="Unklar").click()
    expect(page.get_by_text("Danke. Die Meldung enthält deine Frage nicht.")).to_be_visible()


def rejected_question(page: Page) -> None:
    page.goto("/")
    ask(page, "Warum?")
    expect(page.locator("#question-error")).to_be_visible()


def unreachable(page: Page) -> None:
    page.goto("/")
    page.route("**/ask", lambda route: route.abort())
    ask(page, WITH_ANSWER)
    expect(page.locator("#unreachable")).to_be_visible()


STATES: dict[str, Callable[[Page], object]] = {
    "start": lambda page: page.goto("/"),
    "situation": open_situation,
    "loading": loading,
    "answer": answer_with_everything_open,
    "term": explained_term,
    "reported answer": reported_answer,
    "removed statement": lambda page: ask_and_expect(page, WITH_INVENTED_CITATION, "Antwort"),
    "abstention": lambda page: ask_and_expect(page, DECLINED, "Enthaltung"),
    "error": lambda page: ask_and_expect(page, WITHOUT_RECORDING, "Fundstellen ohne Antwort"),
    "rejected question": rejected_question,
    "unreachable": unreachable,
    "section": lambda page: page.goto(f"/sections/{CITED}"),
    "unknown section": lambda page: page.goto("/sections/rpo-2026:§999"),
    "unknown page": lambda page: page.goto("/unknown"),
    "search": lambda page: page.goto("/search"),
    "search with hits": lambda page: page.goto("/search?q=mündliche+Prüfung"),
    "search without hits": lambda page: page.goto("/search?q=xyzzyplugh&retriever=lexical"),
    "rejected search": lambda page: page.goto("/search?q=a"),
    "imprint": lambda page: page.goto("/impressum"),
    "privacy notice": lambda page: page.goto("/datenschutz"),
    "terms of use": lambda page: page.goto("/nutzungshinweise"),
}


@pytest.mark.parametrize("state", STATES)
def test_no_serious_finding(page: Page, state: str) -> None:
    """T-E-06"""
    STATES[state](page)
    expect_accessible(page)


def test_no_serious_finding_with_too_many_questions(page: Page, public_url: str) -> None:
    """T-E-06"""
    page.goto(public_url)
    ask_until_limited(page)
    expect_accessible(page)


def test_no_serious_finding_while_the_database_is_down(page: Page, broken_url: str) -> None:
    """T-E-06"""
    page.goto("/")
    answer_from(page, broken_url)
    ask(page, WITH_ANSWER)
    expect(heading(page, "Störung")).to_be_visible()
    expect_accessible(page)

    page.goto(broken_url)
    expect(heading(page, "Störung")).to_be_visible()
    expect_accessible(page)


@pytest.mark.browser_context_args(color_scheme="dark")
def test_dark_setting_of_the_system_keeps_the_light_page(page: Page) -> None:
    """The pages have one appearance. A half dark one would lose its contrast."""
    ask_and_expect(page, WITH_ANSWER, "Antwort")
    expect(page.locator("html")).to_have_css("background-color", "rgb(255, 255, 255)")
    expect(page.locator("html")).to_have_css("color-scheme", "light")
    expect_accessible(page)


def tab_to(page: Page, target: Locator) -> None:
    for _ in range(_MOST_TABS):
        page.keyboard.press("Tab")
        if target.evaluate("element => element === document.activeElement"):
            return
    pytest.fail(f"{target} was not reached with {_MOST_TABS} tabs")


def test_question_and_evidence_with_the_keyboard(page: Page) -> None:
    """T-E-06: the flow of T-E-01 and T-E-02"""
    page.goto("/")
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Zum Inhalt springen")
    expect(skip).to_be_focused()
    expect(skip).to_be_in_viewport(ratio=1)
    page.keyboard.press("Enter")
    page.keyboard.press("Tab")
    field = page.get_by_label("Deine Frage")
    expect(field).to_be_focused()

    page.keyboard.type(WITH_ANSWER)
    page.keyboard.press("Enter")
    expect(heading(page, "Antwort")).to_be_focused()
    tab_to(page, page.get_by_role("link", name=CITATION_NAME, exact=True).first)
    page.keyboard.press("Enter")
    expect(page.get_by_role("article").get_by_role("heading")).to_be_focused()
    tab_to(page, page.get_by_role("link", name="Zurück zur Antwort"))
    page.keyboard.press("Enter")
    expect(heading(page, "Antwort")).to_be_focused()


def test_explanation_of_a_term_with_the_keyboard(page: Page) -> None:
    ask_and_expect(page, HIGH_STAKES_EXAMPLE, "Antwort")
    term = page.get_by_role("button", name=TERM, exact=True)
    tab_to(page, term)
    page.keyboard.press("Enter")
    explanation = page.get_by_role("group", name=EXPLANATION)
    expect(explanation).to_be_visible()
    page.keyboard.press("Escape")
    expect(explanation).to_be_hidden()
    expect(term).to_be_focused()
