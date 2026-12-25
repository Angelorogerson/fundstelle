"""T-U-62 to T-U-66 and T-U-68: hints for students (FR-HI)."""

from datetime import date

import pytest

from fundstelle.domain.answer import NoticeType, Statement, StatementKind
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.hints import (
    applies_to_notice,
    check_deadlines,
    contacts_for,
    covers,
    find_terms,
    is_high_stakes,
    statement_kind,
    term_note,
    topic_of,
)
from fundstelle.domain.models import DocumentInfo
from tests.corpus import rpo_sections

FAILED = Topic("failed_exam", "Nicht bestanden", section_paths=("rpo:§23", "spo:§9"))
THESIS = Topic("thesis", "Abschlussarbeit", section_paths=("rpo:§20", "rpo:§21.1"))
CHEATING = Topic("cheating", "Täuschung", high_stakes=True, section_paths=("rpo:§26",))
TOPICS = (FAILED, THESIS, CHEATING)


def deadline(text: str) -> Statement:
    return Statement(text, StatementKind.DEADLINE, (0,))


def test_unknown_kinds_become_answers() -> None:  # T-U-62
    assert statement_kind("condition") is StatementKind.CONDITION
    for value in (None, "", "Frist", 1, [], {}):
        assert statement_kind(value) is StatementKind.ANSWER


@pytest.mark.parametrize(
    "text",
    [
        "Der Rücktritt ist unverzüglich schriftlich zu erklären.",
        "Die Wiederholung muss innerhalb von zwei Semestern erfolgen.",
        "Die Frist beträgt einen Monat.",
        "Der Widerspruch ist binnen 14 Tagen einzulegen.",
        "Zwischen Bekanntgabe und Prüfung liegt mindestens eine Woche.",
        "Die Anmeldung ist bis zum Ende der Vorlesungszeit möglich.",
        "Spätestens am Prüfungstag.",
        "Vor Beginn der Prüfung.",
        "Die Ordnung gilt ab 1. Oktober 2026.",
        "Der Antrag ist am 15.01. fällig.",
        "Die Prüfung ist im 3. Semester abzulegen.",
        "Nach zwölf Werktagen gilt der Antrag als genehmigt.",
        "Zugelassen wird nach vier Fachsemestern.",
    ],
)
def test_deadlines_with_a_time_stay(text: str) -> None:  # T-U-63
    assert check_deadlines([deadline(text)]) == ((deadline(text),), 0)


@pytest.mark.parametrize(
    "text",
    [
        "Für die Wiederholung gilt eine Frist.",
        "Der Antrag ist binnen der vorgesehenen Frist zu stellen.",
        "Es gibt kein Semester ohne Prüfungen.",
        "Nach § 23 Abs. 1 sind zwei Versuche möglich.",
    ],
)
def test_deadlines_without_a_time_become_answers(text: str) -> None:  # T-U-63
    other = Statement("Für die Zulassung gilt eine Frist.", StatementKind.CONDITION, (1,))
    checked, changed = check_deadlines([other, deadline(text)])
    assert checked == (other, Statement(text, StatementKind.ANSWER, (0,)))
    assert changed == 1


def test_time_expressions_of_the_real_regulation_are_known() -> None:  # T-U-63
    signs = ("Monat", "Wochen ", "unverzüglich", "pätestens")
    texts = [s.text for s in rpo_sections() if any(sign in s.text for sign in signs)]
    assert len(texts) > 10
    assert [text for text in texts if check_deadlines([deadline(text)])[1]] == []


@pytest.mark.parametrize(
    ("path", "section_id", "expected"),
    [
        ("rpo:§23", "rpo-2026:§23", True),
        ("rpo:§23", "rpo-2026:§23.1", True),
        ("rpo:§23", "rpo-2022:§23.1~2", True),
        ("rpo:§23.1", "rpo-2026:§23.1~2", True),
        ("rpo:§23.1", "rpo-2026:§23.10", False),
        ("rpo:§23.1", "rpo-2026:§23", False),
        ("rpo:§2", "rpo-2026:§23", False),
        ("rpo:§23", "rpo-2026:§23a", False),
        ("rpo:§23", "spo-2026:§23", False),
    ],
)
def test_a_path_covers_its_parts(path: str, section_id: str, expected: bool) -> None:
    assert covers(path, section_id) is expected


def test_most_citations_decide_the_topic() -> None:  # T-U-64
    assert topic_of(["rpo-2026:§23.1", "rpo-2026:§26.1", "spo-2024:§9"], TOPICS) is FAILED
    assert topic_of(["rpo-2026:§21.1", "rpo-2026:§20.4"], TOPICS) is THESIS


def test_no_topic_without_a_clear_winner() -> None:  # T-U-64
    assert topic_of(["rpo-2026:§23.1", "rpo-2026:§26.1"], TOPICS) is None
    assert topic_of(["rpo-2026:§21.2"], TOPICS) is None
    assert topic_of([], TOPICS) is None
    assert topic_of(["rpo-2026:§23.1"], ()) is None


@pytest.mark.parametrize(
    ("question", "topic", "expected"),
    [
        ("Wie geht es weiter?", CHEATING, True),
        ("Das war mein Letzter  Versuch!", None, True),
        ("Droht mir die Exmatrikulation?", FAILED, True),
        ("Wie oft darf ich wiederholen?", FAILED, False),
        ("Wie oft darf ich wiederholen?", None, False),
    ],
)
def test_high_stakes(question: str, topic: Topic | None, expected: bool) -> None:  # T-U-65
    assert is_high_stakes(question, topic, ["letzter versuch", "Exmatrikulation"]) is expected


def test_contacts() -> None:
    """FR-HI-05"""
    office, advice, board = (
        Contact(key, key, "Einheit", "https://example.org", date(2027, 1, 15), default)
        for key, default in (("office", False), ("advice", True), ("board", False))
    )
    known = (office, advice, board)
    topic = Topic("t", "T", contact_keys=("board", "office", "unknown"))
    assert contacts_for(topic, known, abstained=False) == (board, office)
    assert contacts_for(topic, known, abstained=True) == (board, office, advice)
    assert contacts_for(None, known, abstained=False) == (advice,)
    general = Topic("t", "T", contact_keys=("advice",))
    assert contacts_for(general, known, abstained=True) == (advice,)


def test_terms_are_whole_words_and_found_once() -> None:  # T-U-66
    period = Term("Frist", ("Frist",), "Eine Zeitspanne.")
    attempt = Term("Fehlversuch", ("Fehlversuch", "Fehlversuche"), "Nicht bestanden.")
    texts = [
        "Alle Fristen und Fehlversuche zählen.",
        "Die FRIST für einen Fehlversuch ist eine Frist.",
    ]
    found = find_terms(texts, [period, attempt])
    assert [match.term for match in found] == [attempt, period]
    assert [texts[m.text_index][m.start : m.end] for m in found] == ["Fehlversuche", "FRIST"]
    assert find_terms(["Befristung"], [period]) == ()


def test_terms_of_several_words() -> None:
    term = Term("letzter Versuch", ("letzten Versuch (3.)",), "Danach ist Schluss.")
    [match] = find_terms(["Im letzten\nVersuch (3.) gilt das."], [term])
    assert (match.start, match.end) == (3, 23)


def test_every_explanation_names_its_source() -> None:
    """FR-HI-06"""
    internal = Term("A", (), "Erklärung", source_section_id="rpo-2026:§23.1")
    note = term_note(internal, "RPO § 23 Abs. 1")
    assert note is not None
    assert (note.source_label, note.source_section_id) == ("RPO § 23 Abs. 1", "rpo-2026:§23.1")
    assert term_note(internal, None) is None
    external = Term("B", (), "Erklärung", source_label="§ 121 BGB", source_url="https://x.de")
    note = term_note(external, None)
    assert note is not None
    assert (note.source_label, note.source_url) == ("§ 121 BGB", "https://x.de")


def info(applies_to: str | None = None, transition: str | None = None) -> DocumentInfo:
    return DocumentInfo(
        "rpo-2026", "rpo", "T", "RPO", "V", date(2026, 10, 1), "0", None, applies_to, transition
    )


def test_validity_notice() -> None:  # T-U-68
    both = applies_to_notice(info("Studienbeginn ab 2026", "rpo-2026:§33"), "§ 33")
    assert both is not None
    assert (both.type, both.section_id) == (NoticeType.APPLIES_TO, "rpo-2026:§33")
    assert both.text == (
        "Gilt laut Ordnung für: Studienbeginn ab 2026."
        " Hast du früher begonnen? Prüfe die Übergangsbestimmungen (§ 33)."
    )
    group = applies_to_notice(info("alle Studierenden."), None)
    assert group is not None
    assert (group.text, group.section_id) == ("Gilt laut Ordnung für: alle Studierenden.", None)
    assert applies_to_notice(info(), None) is None
