"""What a visitor does, and the questions with a recording.

The recordings in `tests/fixtures/recordings/e2e.jsonl` are written by hand from the text of
the regulations. They are test data, not checked answers of Fundstelle.
"""

import re

from playwright.sync_api import Locator, Page, Route, expect

WITH_ANSWER = "Wie oft darf ich eine Prüfung wiederholen?"
SHORT_ANSWER = "Eine nicht bestandene Prüfungsleistung kannst du grundsätzlich zweimal wiederholen."
CITED = "rpo-2026:§23.1"
CITATION_NAME = "Fundstelle 1: Rahmenprüfungsordnung der htw saar § 23 Abs. 1"
DISCLAIMER = "Hinweis: Keine verbindliche Auskunft. Maßgeblich ist der Originaltext."

HIGH_STAKES_TOPIC = "Bewertung anfechten"
HIGH_STAKES_EXAMPLE = "Ich kann am Termin der Klausureinsicht nicht. Bekomme ich einen anderen?"
TERM = "wichtigen Grund"
EXPLANATION = "Begriff: wichtiger Grund"

WITH_INVENTED_CITATION = (
    "Wie beantrage ich einen Nachteilsausgleich wegen einer chronischen Krankheit?"
)
# It names a section, so the search never abstains before the recording is asked.
DECLINED = "Steht in § 13 etwas zum Semesterticket?"
WITHOUT_RECORDING = "Wie melde ich mich zu einer Prüfung an?"


def ask(page: Page, question: str) -> None:
    page.get_by_label("Deine Frage").fill(question)
    page.get_by_role("button", name="Fragen", exact=True).click()


def heading(page: Page, name: str) -> Locator:
    return page.get_by_role("heading", name=name, exact=True)


def ask_and_expect(page: Page, question: str, name: str) -> None:
    """Ask on the start page and wait for an answer with this heading."""
    page.goto("/")
    ask(page, question)
    expect(heading(page, name)).to_be_visible()


def topic(page: Page, title: str) -> Locator:
    return page.locator(".topic-list > li", has=page.get_by_text(title, exact=True))


def ask_until_limited(page: Page) -> None:
    """Ask again until the limit is reached: a new minute may begin after the first question."""
    limited = heading(page, "Zu viele Anfragen")
    for _ in range(3):
        ask(page, WITH_ANSWER)
        expect(page.locator("#loading")).to_be_hidden()
        expect(page.locator("#answer h2").first).to_be_visible()
        if limited.is_visible():
            return
    expect(limited).to_be_visible()


def answer_from(page: Page, url: str) -> None:
    """Let another server answer the questions of this page."""

    def forward(route: Route) -> None:
        route.fulfill(response=route.fetch(url=f"{url}/ask"))

    page.route("**/ask", forward)


class HeldQuestion:
    """Keeps a question on its way to the server until `release`."""

    def __init__(self, page: Page) -> None:
        self._page = page
        self._routes: list[Route] = []
        page.route("**/ask", lambda route: self._routes.append(route))

    def release(self) -> None:
        # The page may show that it is loading before Playwright reports the request.
        for _ in range(500):
            if self._routes:
                break
            self._page.wait_for_timeout(10)
        self._routes.pop().continue_()


def expect_whole_page(page: Page) -> None:
    """A fragment has neither the header nor the footer."""
    expect(page.get_by_role("link", name="Fundstelle", exact=True)).to_be_visible()
    expect(page.get_by_text("Kein Angebot der htw saar.")).to_be_visible()


def path_of(section_id: str) -> re.Pattern[str]:
    """The end of the address of a section; browsers write `§` in either form."""
    doc_key, _, path = section_id.partition(":")
    encoded = re.escape(path).replace("§", "(?:§|%C2%A7)")
    return re.compile(rf"/sections/{re.escape(doc_key)}:{encoded}$")
