"""Every state of an answer has its own view (09, sections 3, 3a and 4)."""

from dataclasses import replace

import pytest

from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    ErrorCode,
    Notice,
    NoticeType,
    Statement,
    StatementKind,
)
from tests.web.page import Element
from tests.web.stand_ins import (
    ADVICE,
    ANSWERED,
    HTMX,
    QUESTION,
    Site,
    abstained,
    failed,
)

ALL_STATES = [
    ANSWERED,
    *(abstained(reason) for reason in AbstainReason),
    *(failed(code) for code in ErrorCode),
]


def shown(answer: Answer) -> Element:
    return Site(answer).ask().by_id("answer")


def statements(view: Element) -> list[Element]:
    return view.by_class("statements")[0].all("li")


def test_answer_with_evidence() -> None:
    view = shown(ANSWERED)
    assert view.by_id("answer-title").text == "Antwort"
    assert view.by_class("origin")[0].text == "KI-Antwort"
    assert f"Deine Frage: {QUESTION}" in view.text
    assert "Hinweis: Keine verbindliche Auskunft. Maßgeblich ist der Originaltext." in view.text
    links = view.one("ol").all("a")
    assert [link.text for link in links] == [
        "Rahmenprüfungsordnung der htw saar, § 23 Abs. 1",
        "Rahmenprüfungsordnung der htw saar, § 28 Abs. 1 (Teil 1)",
    ]
    assert links[0].attrs["href"] == "/sections/rpo-2026:%C2%A723.1"
    assert "(Fassung vom 14.07.2026, gültig ab 01.10.2026)" in view.one("ol").text


def test_evidence_numbers_are_links_with_a_name() -> None:
    view = shown(ANSWERED)
    links = statements(view)[1].by_class("citation")
    assert [link.text for link in links] == ["[1]", "[2]"]
    assert links[1].attrs["aria-label"] == (
        "Fundstelle 2: Rahmenprüfungsordnung der htw saar § 28 Abs. 1 (Teil 1)"
    )
    assert links[1].attrs["href"] == links[1].attrs["hx-get"] == "/sections/rpo-2026:%C2%A728.1~1"


def test_kinds_are_words_before_the_statement() -> None:
    view = shown(ANSWERED)
    assert [item.all("p")[0].text for item in statements(view)] == [
        "Du kannst sie zweimal wiederholen. [1]",
        "Bedingung: Wenn du krank bist, zählt es nicht. [1] [2]",
        "Frist: Der Antrag ist unverzüglich zu stellen. [2]",
        "Zuständig: Der Prüfungsausschuss entscheidet. [2]",
        "Folge: Drei Fehlversuche beenden das Studium. [1]",
        "Jeder Fehlversuch zählt. [1]",
    ]
    assert [len(item.by_class("short-answer")) for item in statements(view)] == [1, 0, 0, 0, 0, 0]


def test_deadlines_stand_in_a_box_above_the_statements() -> None:
    view = shown(ANSWERED)
    box = view.by_class("deadlines")[0]
    assert box.one("h3").text == "Fristen"
    assert box.one("li").all("p")[0].text == "Der Antrag ist unverzüglich zu stellen. [2]"
    assert view.text.index("Fristen") < view.text.index("Du kannst sie zweimal")
    without = replace(ANSWERED, statements=ANSWERED.statements[:2])
    assert not shown(without).by_class("deadlines")


def test_order_of_the_parts() -> None:
    notices = (Notice(NoticeType.APPLIES_TO, "Gilt laut Ordnung für: alle."), ADVICE)
    text = shown(replace(ANSWERED, notices=notices)).text
    parts = [ADVICE.text, "Fristen", "Du kannst sie", "Fundstellen", "Gilt laut", "Nicht aus der"]
    positions = [text.index(part) for part in parts]
    assert positions == sorted(positions)


@pytest.mark.parametrize("answer", ALL_STATES)
def test_advice_comes_first_in_every_state(answer: Answer) -> None:
    view = shown(replace(answer, notices=(ADVICE,)))
    box = view.by_class("advice")[0]
    assert box.all("p")[0].text == (
        "Wichtig: Hier geht es um viel. Lass dich beraten, bevor eine Frist abläuft."
    )
    assert view.by_class("box")[0] is box
    assert not shown(answer).by_class("advice")


def test_validity_names_the_transitional_provisions() -> None:
    text = "Gilt laut Ordnung für: Studienbeginn ab Wintersemester 2026/27."
    notice = Notice(NoticeType.APPLIES_TO, text, "rpo-2026:§32.1")
    view = shown(replace(ANSWERED, notices=(notice,)))
    assert (
        f"{text} Hast du früher begonnen? Prüfe die Übergangsbestimmungen (§ 32 Abs. 1)."
        in view.text
    )
    assert view.all("a", href="/sections/rpo-2026:%C2%A732.1")
    plain = shown(replace(ANSWERED, notices=(replace(notice, section_id=None),)))
    assert text in plain.text
    assert "Hast du früher begonnen?" not in plain.text


def test_contacts_are_marked_as_not_from_the_regulations() -> None:
    box = shown(ANSWERED).by_id("contacts")
    assert box.one("h3").text == "Wer hilft weiter?"
    assert box.one("a", href="https://example.org/pruefungsamt").text == "Prüfungsamt"
    assert "Studierendenservice" in box.text
    assert "Nicht aus der Ordnung, gepflegt am 20.12.2026" in box.text
    assert not shown(replace(ANSWERED, contacts=())).has_id("contacts")


def test_terms_open_through_a_button() -> None:
    view = shown(ANSWERED)
    buttons = view.by_class("term")
    # Each term once, in the order of the page, in the form the statement uses.
    assert [button.text for button in buttons] == ["unverzüglich", "Fehlversuche"]
    explanation = view.by_id(buttons[1].attrs["popovertarget"])
    assert "popover" in explanation.attrs
    assert "Begriff: Fehlversuch" in explanation.text
    assert "Ein Prüfungsversuch, der als nicht bestanden zählt." in explanation.text
    assert "Erklärung von Fundstelle, kein Wortlaut der Ordnung." in explanation.text
    assert explanation.one("a").text == "RPO, § 23 Abs. 1"
    assert explanation.one("a").attrs["href"] == "/sections/rpo-2026:%C2%A723.1"
    external = view.by_id(buttons[0].attrs["popovertarget"]).one("a")
    assert external.attrs["href"] == "https://www.gesetze-im-internet.de/bgb/__121.html"
    assert "hx-get" not in external.attrs


@pytest.mark.parametrize(
    ("removed", "text"),
    [
        (1, "Eine Aussage ohne gültigen Beleg wurde entfernt."),
        (2, "2 Aussagen ohne gültigen Beleg wurden entfernt."),
    ],
)
def test_removed_statements_are_reported(removed: int, text: str) -> None:
    assert text in shown(replace(ANSWERED, removed_statements=removed)).text
    assert "ohne gültigen Beleg" not in shown(ANSWERED).text


def test_recording_is_named() -> None:
    view = shown(replace(ANSWERED, is_recording=True))
    assert view.by_class("origin")[0].text == "Geprüfte Beispielantwort"
    assert "Modell: Aufzeichnung" in view.text
    assert "test-model" not in view.text


@pytest.mark.parametrize(
    ("reason", "text"),
    [
        (
            AbstainReason.NO_RELEVANT_SECTION,
            "Zu dieser Frage habe ich in den Dokumenten keine passende Regel gefunden."
            " Das heißt nicht, dass es keine Regel gibt.",
        ),
        (
            AbstainReason.MODEL_DECLINED,
            "Die gefundenen Stellen beantworten die Frage nicht eindeutig.",
        ),
        (
            AbstainReason.SECTION_BLOCKED,
            "Zu diesem Paragrafen wird gerade eine Antwort überprüft. Bitte lies den Originaltext.",
        ),
        (
            AbstainReason.INSUFFICIENT_CITATIONS,
            "Ich konnte keine Antwort bilden, die sich vollständig belegen lässt.",
        ),
    ],
)
def test_abstention(reason: AbstainReason, text: str) -> None:
    view = shown(abstained(reason))
    assert view.by_id("answer-title").text == "Enthaltung"
    assert view.by_class("box")[0].text == text
    nearest = "Am nächsten kommen diese Stellen (keine Antwort, nur zum Nachlesen):"
    assert nearest in view.text
    assert view.by_class("sections")[0].one("a").text.endswith("§ 23 Abs. 1")
    assert view.text.index(nearest) < view.text.index("Wer hilft weiter?")
    for absent in ("KI-Antwort", "Fundstellen", "Fristen"):
        assert absent not in view.text


def test_abstention_without_any_section() -> None:
    answer = replace(abstained(AbstainReason.NO_RELEVANT_SECTION), nearest_sections=(), hits=())
    view = shown(answer)
    assert "Am nächsten kommen" not in view.text
    assert "Die Suche hat keine Stellen gefunden." in view.text


UNAVAILABLE = (
    "Die Antwort konnte gerade nicht erzeugt werden."
    " Diese Stellen passen am besten zu deiner Frage:"
)
NO_QUOTA = (
    "Eigene Fragen sind pro Tag begrenzt, für heute ist das Kontingent aufgebraucht."
    " Die Beispielfragen funktionieren immer."
    " Diese Stellen passen am besten zu deiner Frage:"
)
RECORDINGS_ONLY = (
    "Zurzeit beantwortet Fundstelle nur die Beispielfragen."
    " Diese Stellen passen am besten zu deiner Frage:"
)


@pytest.mark.parametrize(
    ("code", "text", "offers_examples"),
    [
        (ErrorCode.MODEL_UNAVAILABLE, UNAVAILABLE, False),
        (ErrorCode.MODEL_TIMEOUT, UNAVAILABLE, False),
        (ErrorCode.INVALID_MODEL_OUTPUT, UNAVAILABLE, False),
        (ErrorCode.QUOTA_EXHAUSTED, NO_QUOTA, True),
        (ErrorCode.NO_RECORDING, RECORDINGS_ONLY, True),
    ],
)
def test_error_shows_sections_to_read(code: ErrorCode, text: str, offers_examples: bool) -> None:
    view = shown(failed(code))
    assert view.by_id("answer-title").text == "Fundstellen ohne Antwort"
    assert view.by_class("box")[0].text == text
    links = view.by_class("sections")[0].all("a")
    assert [link.text for link in links] == ["RPO, § 23 Abs. 1", "RPO, § 28 Abs. 1 (Teil 1)"]
    assert bool(view.all("button", name="question")) is offers_examples
    assert code.value not in view.text
    assert "KI-Antwort" not in view.text


def test_error_without_hits_promises_none() -> None:
    view = shown(replace(failed(ErrorCode.MODEL_TIMEOUT), hits=()))
    assert view.by_class("box")[0].text == "Die Antwort konnte gerade nicht erzeugt werden."
    assert not view.by_class("sections")


def test_retrieval_view() -> None:
    details = shown(ANSWERED).by_class("retrieval")[0]
    assert "open" not in details.attrs
    assert details.one("summary").text == "Wie wurde gesucht?"
    assert [cell.text for cell in details.all("th")] == [
        "Rang",
        "Fundstelle",
        "Volltext-Rang",
        "Volltext-Wert",
        "Vektor-Rang",
        "Ähnlichkeit",
        "Fusionswert",
        "Im Kontext",
    ]
    rows = [[cell.text for cell in row.all("td")] for row in details.all("tr")[1:]]
    assert rows == [
        ["1", "RPO, § 23 Abs. 1", "2", "0,081", "1", "0,874", "0,0325", "Ja, Nr. 1"],
        [
            "2",
            "RPO, § 28 Abs. 1 (Teil 1) (in der Frage genannt)",
            "–",
            "–",
            "2",
            "0,800",
            "0,0161",
            "Nein",
        ],
    ]
    assert (
        "Suche 120 ms · Sprachmodell 14800 ms · Gesamt 14950 ms · Modell: test-model"
        " · Prompt: answer_v1" in details.text
    )
    assert "Wie funktioniert die Suche?" in details.text


def test_retrieval_view_without_a_model() -> None:
    text = shown(abstained(AbstainReason.NO_RELEVANT_SECTION)).by_class("retrieval")[0].text
    assert "Suche 80 ms · Gesamt 81 ms" in text
    assert "Sprachmodell" not in text
    assert "Modell:" not in text


def test_statement_is_escaped() -> None:
    attack = "<script>alert(1)</script> Fehlversuch <b>x</b>"
    answer = replace(ANSWERED, statements=(Statement(attack, StatementKind.DEADLINE, (0,)),))
    for options in ({}, {"headers": HTMX}):
        html = Site(answer).client.post("/ask", data={"question": QUESTION}, **options).text
        assert "<script>alert" not in html
        assert "<b>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    item = statements(shown(answer))[0]
    assert item.all("p")[0].text == f"Frist: {attack} [1]"


@pytest.mark.parametrize("answer", ALL_STATES)
def test_fragment_equals_the_whole_page(answer: Answer) -> None:
    fragment = Site(answer).ask(headers=HTMX)
    controls = fragment.by_id("controls")
    assert shown(answer).text == fragment.text.removesuffix(controls.text).strip()
