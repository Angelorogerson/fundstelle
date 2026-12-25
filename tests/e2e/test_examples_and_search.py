"""T-E-04: example questions, and how the search worked."""

import re

from playwright.sync_api import Page, expect

from tests.e2e.actions import heading, path_of

EXAMPLE = "Wie lange dauert eine mündliche Prüfung?"
SECTION_OF_EXAMPLE = "rpo-2026:§16.1"
LINK_OF_EXAMPLE = "RPO, § 16 Abs. 1"


def test_example_asks_its_question(page: Page) -> None:
    """T-E-04"""
    page.goto("/")
    page.get_by_role("button", name=EXAMPLE, exact=True).click()
    expect(heading(page, "Antwort")).to_be_focused()
    expect(page.get_by_text(f"Deine Frage: {EXAMPLE}")).to_be_visible()
    expect(page.locator(".statements li").first).to_contain_text("mindestens 15 und höchstens 45")
    expect(page.get_by_text("Geprüfte Beispielantwort")).to_be_visible()


def test_answer_explains_the_search(page: Page) -> None:
    """T-E-04"""
    page.goto("/")
    page.get_by_role("button", name=EXAMPLE, exact=True).click()
    expect(heading(page, "Antwort")).to_be_visible()
    hits = page.locator(".hits tbody tr")
    expect(hits.first).to_be_hidden()

    page.get_by_text("Wie wurde gesucht?").click()
    expect(hits).to_have_count(10)
    expect(hits.first.locator('[data-label="Rang"]')).to_have_text("1")
    expect(hits.first.locator('[data-label="Fusionswert"]')).to_have_text(
        re.compile(r"^\s*0,\d{4}\s*$")
    )
    used = hits.filter(has=page.get_by_role("link", name=LINK_OF_EXAMPLE, exact=True))
    expect(used.locator('[data-label="Im Kontext"]')).to_have_text(re.compile(r"Ja, Nr\. \d"))
    expect(
        page.get_by_text(
            re.compile(
                r"^Suche \d+ ms · Sprachmodell \d+ ms · Gesamt \d+ ms"
                r" · Modell: Aufzeichnung · Prompt: answer_v1$"
            )
        )
    ).to_be_visible()


def test_search_without_an_answer(page: Page) -> None:
    page.goto("/")
    page.get_by_role("link", name="Nur suchen").click()
    page.get_by_label("Suchbegriff oder Frage").fill("Dauer einer mündlichen Prüfung")
    page.get_by_role("button", name="Suchen").click()
    expect(heading(page, "Gefundene Stellen")).to_be_visible()
    hits = page.locator(".hits tbody tr")
    expect(hits).to_have_count(10)

    hits.get_by_role("link", name=LINK_OF_EXAMPLE, exact=True).click()
    expect(page).to_have_url(path_of(SECTION_OF_EXAMPLE))
    page.go_back()
    expect(hits).to_have_count(10)
    expect(page.get_by_label("Suchbegriff oder Frage")).to_have_value(
        "Dauer einer mündlichen Prüfung"
    )


def test_search_without_hits(page: Page) -> None:
    page.goto("/search?q=xyzzyplugh&retriever=lexical")
    expect(heading(page, "Keine Stellen gefunden")).to_be_visible()
    expect(page.get_by_label("Verfahren")).to_have_value("lexical")
