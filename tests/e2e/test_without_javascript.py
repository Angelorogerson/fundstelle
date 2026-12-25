"""Every flow works without JavaScript, with whole pages instead of fragments."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.actions import (
    CITATION_NAME,
    CITED,
    HIGH_STAKES_EXAMPLE,
    HIGH_STAKES_TOPIC,
    SHORT_ANSWER,
    WITH_ANSWER,
    ask,
    expect_whole_page,
    heading,
    path_of,
    topic,
)

pytestmark = pytest.mark.browser_context_args(java_script_enabled=False)


def test_form_is_sent_by_the_browser(page: Page) -> None:
    page.goto("/")
    ask(page, WITH_ANSWER)
    expect(page).to_have_url(re.compile("/ask$"))
    expect(page).to_have_title("Antwort – Fundstelle")
    expect_whole_page(page)
    expect(page.locator(".statements li").first).to_contain_text(SHORT_ANSWER)
    expect(page.get_by_label("Deine Frage")).to_have_value(WITH_ANSWER)

    page.get_by_role("link", name=CITATION_NAME, exact=True).first.click()
    expect(page).to_have_url(path_of(CITED))
    expect_whole_page(page)


def test_example_of_a_life_situation(page: Page) -> None:
    page.goto("/")
    situation = topic(page, HIGH_STAKES_TOPIC)
    situation.locator("summary").click()
    situation.get_by_role("button", name=HIGH_STAKES_EXAMPLE).click()
    expect(heading(page, "Antwort")).to_be_visible()
    expect(heading(page, "Fristen")).to_be_visible()


def test_question_that_is_too_short(page: Page) -> None:
    page.goto("/")
    ask(page, "Warum?")
    expect(page).to_have_url(re.compile("/ask$"))
    expect_whole_page(page)
    field = page.get_by_label("Deine Frage")
    expect(field).to_have_value("Warum?")
    expect(field).to_have_accessible_description(
        re.compile(r"^Bitte stelle eine Frage mit 8 bis 500 Zeichen\.")
    )
