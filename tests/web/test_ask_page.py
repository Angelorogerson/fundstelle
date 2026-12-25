"""The page with the question, its life situations and the way to an answer (09)."""

import pytest

from fundstelle.config import Environment
from fundstelle.domain.errors import UnknownTopicError
from tests.web.stand_ins import EXAMPLES, HTMX, QUESTION, TOPICS, Site

INVALID = "Bitte stelle eine Frage mit 8 bis 500 Zeichen."


def test_start_page_explains_itself() -> None:
    page = Site().get("/")
    assert page.one("title").text == "Fundstelle"
    assert (
        "Durchsucht: Rahmenprüfungsordnung der htw saar (Fassung vom 14.07.2026)"
        in page.one("header").text
    )
    assert "09.11.2022" not in page.text
    for sentence in (
        "Fragen an die Prüfungsordnung – mit Beleg oder gar nicht.",
        "Öffentliche Beta. Antworten erzeugt eine KI aus der Prüfungsordnung. Freie Fragen"
        " werden dafür an Cloudflare gesendet. Gib keine persönlichen Daten ein.",
        "Du musst nichts über dich verraten. Fragen werden nicht gespeichert.",
        "Suche Fundstellen … Die Antwort eines lokalen Modells kann bis zu 30 Sekunden dauern.",
        "Kein Angebot der htw saar.",
    ):
        assert sentence in page.text
    assert page.by_id("answer").text.startswith(
        "Stell eine Frage zur Prüfungsordnung. Jede Aussage der Antwort nennt den Paragrafen,"
        " auf den sie sich stützt. Findet Fundstelle keine passende Regel, sagt es das."
    )
    assert page.by_id("answer").attrs["aria-live"] == "polite"
    # A cursor in the field would open the keyboard of a phone over the life situations.
    assert not [element for element in page.walk() if "autofocus" in element.attrs]


def test_question_form_works_without_javascript() -> None:
    page = Site().get("/")
    form = next(f for f in page.all("form") if f.has_id("question"))
    assert (form.attrs["method"], form.attrs["action"]) == ("post", "/ask")
    assert form.one("textarea").attrs["name"] == "question"
    assert form.one("label").text == "Deine Frage"
    assert form.one("button", type="submit").text == "Fragen"


def test_topics_open_their_example_questions() -> None:
    page = Site().get("/")
    items = page.by_class("topic-list")[0].all("details")
    assert [item.by_class("topic-title")[0].text for item in items] == [t.title for t in TOPICS]
    assert items[0].by_class("topic-description")[0].text == "Wiederholung, Versuche, Fristen"
    form = items[0].one("form", method="post", action="/ask")
    assert form.one("input", type="hidden", name="topic").attrs["value"] == "failed_exam"
    buttons = form.all("button", type="submit", name="question")
    assert tuple(button.attrs["value"] for button in buttons) == TOPICS[0].examples
    assert tuple(button.text for button in buttons) == TOPICS[0].examples


def test_example_questions_are_buttons() -> None:
    answer = Site().get("/").by_id("answer")
    buttons = answer.all("button", type="submit", name="question")
    assert tuple(button.attrs["value"] for button in buttons) == EXAMPLES


def test_question_reaches_the_service() -> None:
    site = Site()
    site.ask(topic="failed_exam")
    site.ask(topic="")
    assert site.asked.calls == [
        {"question": QUESTION, "topic": "failed_exam", "request_id": "c0ffee12"},
        {"question": QUESTION, "topic": None, "request_id": "c0ffee12"},
    ]


def test_whole_page_without_htmx() -> None:
    page = Site().ask()
    assert page.one("title").text == "Antwort – Fundstelle"
    assert page.by_id("answer").has_id("answer-title")
    assert page.by_id("question").text == QUESTION
    assert "open" not in page.by_class("topics")[0].attrs


def test_fragment_for_htmx_renews_the_form() -> None:
    fragment = Site().ask(headers=HTMX)
    assert not fragment.all("html")
    assert "autofocus" in fragment.by_id("answer-title").attrs
    controls = fragment.by_id("controls")
    assert controls.attrs["hx-swap-oob"] == "true"
    assert controls.by_id("question").text == QUESTION
    assert "hx-swap-oob" not in Site().ask().by_id("controls").attrs


@pytest.mark.parametrize("question", ["", "kurz", "x" * 501])
def test_invalid_question_is_explained_at_the_field(question: str) -> None:
    page = Site().ask(question, status=422)
    field = page.by_id("question")
    assert field.text == question
    assert field.attrs["aria-invalid"] == "true"
    assert "question-error" in field.attrs["aria-describedby"].split()
    assert page.by_id("question-error").text == INVALID


def test_missing_question_is_explained_too() -> None:
    response = Site().client.post("/ask")
    assert response.status_code == 422
    assert INVALID in response.text


def test_invalid_question_replaces_only_the_form() -> None:
    site = Site()
    response = site.client.post("/ask", data={"question": "kurz"}, headers=HTMX)
    assert response.status_code == 422
    assert response.headers["HX-Retarget"] == "#controls"
    assert response.headers["HX-Reswap"] == "outerHTML"
    fragment = site.ask("kurz", status=422, headers=HTMX)
    assert [child.attrs["id"] for child in fragment.children if not isinstance(child, str)] == [
        "controls"
    ]
    assert fragment.by_id("question-error").text == INVALID


def test_unknown_topic_is_a_friendly_message() -> None:
    page = Site(UnknownTopicError("intern")).ask(topic="unbekannt", status=422)
    assert page.by_id("question-error").text == (
        "Diese Lebenslage gibt es nicht. Bitte sende die Frage noch einmal."
    )
    assert "intern" not in page.text
    assert page.by_id("question").text == QUESTION


def test_waking_up_is_announced_in_operation_only() -> None:
    text = (
        "Der kostenlose Dienst ist gerade aufgewacht."
        " Das dauert beim ersten Aufruf bis zu einer Minute."
    )
    message = Site(env=Environment.PRODUCTION).get("/").by_id("cold-start")
    assert message.text == text
    assert "hidden" in message.attrs
    assert not Site().get("/").has_id("cold-start")


def test_question_is_escaped() -> None:
    """The part of T-S-05 that needs no browser."""
    attack = '<script>alert(1)</script> "><img src=x onerror=alert(1)>'
    site = Site()
    for options in ({}, {"headers": HTMX}):
        html = site.client.post("/ask", data={"question": attack}, **options).text
        assert "<script>alert" not in html
        assert "<img" not in html
        assert site.ask(attack, **options).by_id("question").text == attack
    assert site.ask("<b>x</b>", status=200).by_id("question").text == "<b>x</b>"
