"""T-E-02: the text behind an answer, and the way back to it."""

import re

from playwright.sync_api import Page, expect

from tests.corpus import rpo_sections
from tests.e2e.actions import (
    CITATION_NAME,
    CITED,
    WITH_ANSWER,
    ask_and_expect,
    expect_whole_page,
    heading,
    path_of,
)

SECTION = next(section for section in rpo_sections() if section.section_id == CITED)


def expect_section(page: Page) -> None:
    view = page.get_by_role("article")
    expect(view.get_by_role("heading", name=SECTION.heading_path, exact=True)).to_be_visible()
    expect(view.locator("blockquote")).to_have_text(SECTION.text)
    expect(view).to_contain_text(
        "Rahmenprüfungsordnung der htw saar · Fassung vom 14.07.2026 · Gültig ab 01.10.2026"
        f" · Seite {SECTION.page_from}"
    )


def test_evidence_opens_below_the_answer(page: Page) -> None:
    """T-E-02"""
    ask_and_expect(page, WITH_ANSWER, "Antwort")
    page.get_by_role("link", name=CITATION_NAME, exact=True).first.click()
    expect_section(page)
    expect(page.get_by_role("heading", name=SECTION.heading_path)).to_be_focused()
    expect(heading(page, "Antwort")).to_be_visible()
    expect(page).to_have_url(re.compile("/$"))

    page.get_by_role("link", name="Zurück zur Antwort").click()
    expect(heading(page, "Antwort")).to_be_focused()


def test_section_has_an_address_of_its_own(page: Page) -> None:
    """T-E-02"""
    page.goto(f"/sections/{CITED}")
    expect_section(page)
    expect_whole_page(page)
    expect(page).to_have_title(f"{SECTION.label} – Fundstelle")
    page.get_by_role("link", name="Eine Frage stellen").click()
    expect(page.get_by_label("Deine Frage")).to_be_visible()


def test_history_shows_whole_pages_after_fragments(page: Page) -> None:
    """The fragment and the page of a section have the same address."""
    ask_and_expect(page, WITH_ANSWER, "Antwort")
    page.get_by_role("link", name=CITATION_NAME, exact=True).first.click()
    expect_section(page)

    page.get_by_role("link", name="Abschnitt als eigene Seite").click()
    expect(page).to_have_url(path_of(CITED))
    expect_section(page)
    expect_whole_page(page)

    page.go_back()
    expect(page).to_have_url(re.compile("/$"))
    expect_whole_page(page)
    expect(page.get_by_label("Deine Frage")).to_be_enabled()
    expect(page.locator("#answer")).not_to_have_attribute("aria-busy", "true")

    page.go_forward()
    expect_section(page)
    expect_whole_page(page)
