"""T-E-08: everything works on a small screen by tapping (NFA-18)."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.actions import (
    DECLINED,
    EXPLANATION,
    HIGH_STAKES_EXAMPLE,
    HIGH_STAKES_TOPIC,
    TERM,
    WITHOUT_RECORDING,
    ask,
    ask_and_expect,
    heading,
    topic,
)
from tests.e2e.conftest import SIZES

pytestmark = [
    pytest.mark.every_browser,
    pytest.mark.parametrize("size", ["phone"], indirect=True),
]

# Half a pixel less is a matter of rounding.
SMALL_CONTROLS = """() => [...document.querySelectorAll(
    "a, button, input:not([type=hidden]), select, textarea, summary")]
  .filter(element => element.checkVisibility() && element.getClientRects().length > 0)
  .map(element => [element, element.getBoundingClientRect()])
  .filter(([, box]) => box.width < 43.5 || box.height < 43.5)
  .map(([element, box]) =>
    `${element.tagName} ${element.textContent.trim()}: ${box.width} x ${box.height}`)"""
OVERFLOW = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def expect_fit_for_a_phone(page: Page) -> None:
    assert page.evaluate(OVERFLOW) == 0
    assert page.evaluate(SMALL_CONTROLS) == []


def test_way_from_a_situation_to_the_text(page: Page) -> None:
    """T-E-08 with the flow of T-E-07"""
    page.goto("/")
    expect_fit_for_a_phone(page)
    situation = topic(page, HIGH_STAKES_TOPIC)
    situation.locator("summary").tap()
    example = situation.get_by_role("button", name=HIGH_STAKES_EXAMPLE)
    expect(example).to_be_visible()
    expect_fit_for_a_phone(page)

    example.tap()
    expect(heading(page, "Antwort")).to_be_visible()
    expect(page.get_by_text("Hier geht es um viel.")).to_be_visible()
    expect(page.get_by_role("region", name="Fristen")).to_be_visible()
    expect(page.get_by_role("region", name="Wer hilft weiter?")).to_be_visible()
    page.get_by_text("Wie wurde gesucht?").tap()
    expect(page.locator(".hits tbody tr").first).to_be_visible()
    expect_fit_for_a_phone(page)

    page.locator(".statements").get_by_role("link", name="Fundstelle 1:").first.tap()
    expect(page.get_by_role("article")).to_be_visible()
    expect_fit_for_a_phone(page)


def test_term_is_explained_by_a_tap(page: Page) -> None:
    """T-E-08"""
    page.goto("/")
    ask(page, HIGH_STAKES_EXAMPLE)
    page.get_by_role("button", name=TERM, exact=True).tap()
    explanation = page.get_by_role("group", name=EXPLANATION)
    expect(explanation).to_be_visible()
    expect(explanation).to_contain_text("Damit wehrst du dich gegen eine Entscheidung.")
    expect(explanation).to_contain_text("Quelle: RPO § 26 Abs. 5")
    expect_fit_for_a_phone(page)
    explanation.get_by_role("button", name="Schließen").tap()
    expect(explanation).to_be_hidden()


@pytest.mark.parametrize("edge", ["start", "center", "end"])
def test_explanation_stays_on_the_screen(page: Page, edge: str) -> None:
    """Wherever the term stands: the explanation opens below it, or above if there is no space."""
    ask_and_expect(page, HIGH_STAKES_EXAMPLE, "Antwort")
    term = page.get_by_role("button", name=TERM, exact=True)
    term.evaluate("(element, block) => element.scrollIntoView({ block })", edge)
    term.tap()
    explanation = page.get_by_role("group", name=EXPLANATION)
    expect(explanation).to_be_visible()
    box = explanation.bounding_box()
    assert box is not None
    width, height = SIZES["phone"]
    # One pixel less is a matter of rounding.
    assert box["x"] >= -1 and box["x"] + box["width"] <= width + 1, box
    assert box["y"] >= -1 and box["y"] + box["height"] <= height + 1, box


@pytest.mark.parametrize(
    ("question", "name"),
    [(DECLINED, "Enthaltung"), (WITHOUT_RECORDING, "Fundstellen ohne Antwort")],
)
def test_states_without_an_answer(page: Page, question: str, name: str) -> None:
    ask_and_expect(page, question, name)
    expect_fit_for_a_phone(page)


@pytest.mark.parametrize(
    "path", ["/search", "/search?q=mündliche+Prüfung", "/sections/rpo-2026:§28.7", "/unknown"]
)
def test_other_pages(page: Page, path: str) -> None:
    page.goto(path)
    expect(page.locator("main h2").first).to_be_visible()
    expect_fit_for_a_phone(page)
