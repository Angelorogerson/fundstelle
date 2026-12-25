"""T-E-01, T-E-03, T-E-05: the states of an answer; T-S-05: script code in a question."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.actions import (
    CITATION_NAME,
    DECLINED,
    DISCLAIMER,
    SHORT_ANSWER,
    WITH_ANSWER,
    WITH_INVENTED_CITATION,
    WITHOUT_RECORDING,
    HeldQuestion,
    ask,
    ask_and_expect,
    heading,
)

SCRIPT = "<script>window.injected = 1</script>"
IMAGE = '<img src="x" onerror="window.injected = 2">'
HOSTILE = f"{SCRIPT}{IMAGE} Wie lange dauert eine mündliche Prüfung?"


@pytest.mark.every_browser
def test_question_gets_an_answer_with_evidence(page: Page) -> None:
    """T-E-01"""
    page.goto("/")
    ask(page, WITH_ANSWER)
    expect(heading(page, "Antwort")).to_be_focused()
    expect(page.get_by_text(f"Deine Frage: {WITH_ANSWER}")).to_be_visible()
    statement = page.locator(".statements li").first
    expect(statement).to_contain_text(SHORT_ANSWER)
    expect(statement.get_by_role("link", name=CITATION_NAME, exact=True)).to_be_visible()
    expect(page.get_by_text("Bedingung:").first).to_be_visible()
    expect(page.locator("ol.sections")).to_contain_text(
        "Rahmenprüfungsordnung der htw saar, § 23 Abs. 1"
        " (Fassung vom 14.07.2026, gültig ab 01.10.2026)"
    )
    expect(page.get_by_text(DISCLAIMER)).to_be_visible()
    expect(page.get_by_label("Deine Frage")).to_have_value(WITH_ANSWER)
    expect(page.get_by_label("Deine Frage")).to_be_enabled()


def test_statement_without_valid_evidence_is_not_shown(page: Page) -> None:
    ask_and_expect(page, WITH_INVENTED_CITATION, "Antwort")
    expect(page.get_by_text("Eine Aussage ohne gültigen Beleg wurde entfernt.")).to_be_visible()
    expect(page.get_by_text("innerhalb von zwei Wochen")).to_have_count(0)
    expect(heading(page, "Fristen")).to_have_count(0)


def test_abstention_keeps_the_nearest_sections_apart(page: Page) -> None:
    """T-E-03"""
    page.goto("/")
    ask(page, DECLINED)
    expect(heading(page, "Enthaltung")).to_be_focused()
    reason = page.get_by_text("Die gefundenen Stellen beantworten die Frage nicht eindeutig.")
    expect(reason).to_be_visible()
    expect(reason.get_by_role("link")).to_have_count(0)
    expect(
        page.get_by_text(
            "Am nächsten kommen diese Stellen (keine Antwort, nur zum Nachlesen):", exact=True
        )
    ).to_be_visible()
    nearest = page.locator("ul.sections li")
    expect(nearest).to_have_count(3)
    expect(nearest.first).to_contain_text("§ 13 Abs.")
    expect(page.locator(".statements")).to_have_count(0)
    expect(heading(page, "Wer hilft weiter?")).to_be_visible()


def test_error_shows_sections_and_no_technical_message(page: Page) -> None:
    """T-E-05: there is no recording and no other model."""
    page.goto("/")
    ask(page, WITHOUT_RECORDING)
    expect(heading(page, "Fundstellen ohne Antwort")).to_be_focused()
    expect(
        page.get_by_text(
            "Freie Fragen sind pro Tag begrenzt, für heute ist das Kontingent aufgebraucht."
            " Die Beispielfragen funktionieren immer."
            " Diese Stellen passen am besten zu deiner Frage:"
        )
    ).to_be_visible()
    hits = page.locator("ul.sections li")
    expect(hits).to_have_count(5)
    expect(hits.first.get_by_role("link")).to_have_text(re.compile(r"^RPO, § \d+"))
    expect(heading(page, "Beispielfragen")).to_be_visible()
    expect(page.locator("#answer")).not_to_contain_text(
        re.compile(r"no_recording|Traceback|Exception|Error|Aufzeichnung gibt|null|None")
    )


def test_page_is_busy_until_the_answer_is_there(page: Page) -> None:
    ask_and_expect(page, WITH_ANSWER, "Antwort")
    question = HeldQuestion(page)
    ask(page, DECLINED)
    expect(page.get_by_text("Suche Fundstellen …")).to_be_visible()
    expect(page.locator("#answer")).to_have_attribute("aria-busy", "true")
    expect(page.get_by_text(SHORT_ANSWER)).to_be_hidden()
    expect(page.get_by_label("Deine Frage")).to_be_disabled()
    expect(page.get_by_role("button", name="Fragen", exact=True)).to_be_disabled()

    question.release()
    expect(heading(page, "Enthaltung")).to_be_visible()
    expect(page.locator("#answer")).not_to_have_attribute("aria-busy", "true")
    expect(page.get_by_text("Suche Fundstellen …")).to_be_hidden()
    expect(page.get_by_label("Deine Frage")).to_be_enabled()


@pytest.mark.parametrize(("setting", "animation"), [("no-preference", "pulse"), ("reduce", "none")])
def test_loading_animation_respects_reduced_motion(
    page: Page, setting: str, animation: str
) -> None:
    page.emulate_media(reduced_motion=setting)
    page.goto("/")
    question = HeldQuestion(page)
    ask(page, WITH_ANSWER)
    loading = page.locator("#loading")
    expect(loading).to_be_visible()
    name = loading.evaluate("element => getComputedStyle(element, '::before').animationName")
    assert name == animation
    question.release()
    expect(heading(page, "Antwort")).to_be_visible()


def test_script_in_a_question_is_text(page: Page) -> None:
    """T-S-05"""
    page.goto("/")
    ask(page, HOSTILE)
    expect(page.get_by_text(f"Deine Frage: {HOSTILE}")).to_be_visible()
    expect(page.get_by_label("Deine Frage")).to_have_value(HOSTILE)
    expect(page.locator("#answer").locator("script, img")).to_have_count(0)
    assert page.evaluate("window.injected") is None


def test_script_in_a_question_is_text_on_the_whole_page(page: Page) -> None:
    """T-S-05 for the form as the browser itself sends it, with scripts still allowed to run."""
    page.route("**/htmx.min.js*", lambda route: route.abort())
    page.goto("/")
    ask(page, HOSTILE)
    expect(page).to_have_url(re.compile("/ask$"))
    expect(page.get_by_text(f"Deine Frage: {HOSTILE}")).to_be_visible()
    expect(page.get_by_label("Deine Frage")).to_have_value(HOSTILE)
    expect(page.locator("main").locator("script, img")).to_have_count(0)
    assert page.evaluate("window.injected") is None


def test_script_in_a_search_is_text(page: Page) -> None:
    page.goto("/search")
    page.get_by_label("Suchbegriff oder Frage").fill(HOSTILE)
    page.get_by_role("button", name="Suchen").click()
    expect(heading(page, "Gefundene Stellen")).to_be_visible()
    expect(page.get_by_label("Suchbegriff oder Frage")).to_have_value(HOSTILE)
    expect(page.locator("main").locator("script, img")).to_have_count(0)
    assert page.evaluate("window.injected") is None
