"""T-E-07: from a life situation to an answer for students."""

import re

from playwright.sync_api import Page, expect

from tests.e2e.actions import HIGH_STAKES_EXAMPLE, HIGH_STAKES_TOPIC, heading, topic

MAINTAINED = re.compile(r"^Nicht aus der Ordnung, gepflegt am \d\d\.\d\d\.\d{4}$")


def test_topic_with_high_stakes(page: Page) -> None:
    """T-E-07"""
    page.goto("/")
    situation = topic(page, HIGH_STAKES_TOPIC)
    example = situation.get_by_role("button", name=HIGH_STAKES_EXAMPLE)
    expect(example).to_be_hidden()
    situation.locator("summary").click()
    example.click()
    expect(heading(page, "Antwort")).to_be_focused()

    advice = page.get_by_text(
        "Wichtig: Hier geht es um viel. Lass dich beraten, bevor eine Frist abläuft."
    )
    deadlines = page.get_by_role("region", name="Fristen")
    statements = page.locator(".statements")
    contacts = page.get_by_role("region", name="Wer hilft weiter?")
    expect(deadlines).to_contain_text("innerhalb eines Monats nach Bekanntgabe der Note")
    expect(deadlines.get_by_role("link", name="Fundstelle 3:")).to_be_visible()
    expect(statements.locator("li").first).to_contain_text("Dann ordnet er die Exmatrikulation an.")
    for word in ("Bedingung:", "Frist:", "Zuständig:", "Folge:"):
        expect(statements.get_by_text(word, exact=True)).to_be_visible()
    expect(contacts.get_by_role("link", name="Prüfungsamt")).to_have_attribute(
        "href", re.compile(r"^https://www\.htwsaar\.de/")
    )
    expect(contacts.get_by_text(MAINTAINED).first).to_be_visible()

    # The order of 09, section 2
    parts = (
        advice,
        deadlines,
        statements,
        heading(page, "Fundstellen"),
        page.get_by_text("Gilt laut Ordnung für:"),
        contacts,
    )
    tops = []
    for part in parts:
        expect(part).to_be_visible()
        box = part.bounding_box()
        assert box is not None
        tops.append(box["y"])
    assert tops == sorted(tops)


def test_topic_without_high_stakes(page: Page) -> None:
    page.goto("/")
    situation = topic(page, "Krank vor oder am Prüfungstag")
    situation.locator("summary").click()
    situation.get_by_role("button", name="Wie schnell muss ich das Attest einreichen?").click()
    expect(heading(page, "Antwort")).to_be_visible()
    expect(page.get_by_role("region", name="Fristen")).to_contain_text("unverzüglich")
    expect(page.get_by_text("Hier geht es um viel.")).to_have_count(0)


def test_only_one_situation_is_open(page: Page) -> None:
    page.goto("/")
    first = topic(page, "Krank vor oder am Prüfungstag")
    second = topic(page, "Abschlussarbeit")
    first.locator("summary").click()
    expect(first.get_by_role("button").first).to_be_visible()
    second.locator("summary").click()
    expect(second.get_by_role("button").first).to_be_visible()
    expect(first.get_by_role("button").first).to_be_hidden()
