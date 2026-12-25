"""Marking of terms and names of paths."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fundstelle.web.views import Explanation, TermMarker, path_label
from tests.corpus import rpo_sections


def marker(*terms: tuple[str, ...]) -> TermMarker:
    return TermMarker(
        (words, Explanation(words[0], words[0], "", "", None, None)) for words in terms
    )


def marked(marker: TermMarker, text: str) -> list[str]:
    result = marker.mark(text)
    assert "".join(part.text for part in result.parts) == text
    return [part.text for part in result.parts if part.explanation]


def test_only_the_first_occurrence_over_all_texts() -> None:
    terms = marker(("Fehlversuch", "Fehlversuche"))
    assert marked(terms, "Nichts davon.") == []
    assert marked(terms, "Zwei FEHLVERSUCHE und ein Fehlversuch.") == ["FEHLVERSUCHE"]
    assert marked(terms, "Ein Fehlversuch.") == []


def test_real_sections_keep_their_text() -> None:
    for section in rpo_sections():
        marked(marker(("Prüfung",), ("Studierende", "Studierenden"), ("§",)), section.text)


def test_whole_words_only() -> None:
    assert marked(marker(("Note",)), "Notenliste, Endnote, Note.") == ["Note"]
    assert marked(marker(("Prüfung",)), "Prüfungsamt und Vorprüfung") == []


def test_longer_term_wins_and_the_other_one_stays_open() -> None:
    terms = marker(("Prüfung",), ("mündliche Prüfung",))
    assert marked(terms, "Eine mündliche Prüfung.") == ["mündliche Prüfung"]
    assert marked(terms, "Eine Prüfung.") == ["Prüfung"]


@given(st.text(alphabet="ab .<&\n"), st.lists(st.text("ab", min_size=1, max_size=3), max_size=4))
def test_marking_never_changes_the_text(text: str, words: list[str]) -> None:
    marked(marker(*((word,) for word in words)), text)


@pytest.mark.parametrize(
    ("path", "label"),
    [
        ("§33", "§ 33"),
        ("§12.3", "§ 12 Abs. 3"),
        ("§12a.3", "§ 12a Abs. 3"),
        ("§28.7~2", "§ 28 Abs. 7 (Teil 2)"),
        ("praeambel", "praeambel"),
    ],
)
def test_path_label(path: str, label: str) -> None:
    assert path_label(path) == label


def test_path_label_equals_the_stored_label() -> None:
    sections = [section for section in rpo_sections() if section.path.startswith("§")]
    assert [path_label(section.path) for section in sections] == [s.label for s in sections]
