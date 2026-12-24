"""T-U-05 to T-U-14: structure and references (FR-CH-01 to 03, 06, 09, 10)."""

import pytest

from fundstelle.domain.models import Block, Line, Structure
from fundstelle.domain.references import extract_references
from fundstelle.domain.structure import detect_structure


def detect(text: str) -> Structure:
    return detect_structure([Line(line, 1) for line in text.splitlines()])


def blocks(text: str) -> dict[str, Block]:
    return {block.path: block for block in detect(text).blocks}


def test_title_on_the_same_line() -> None:  # T-U-05
    block = blocks("§ 15 Wiederholung von Prüfungen\nText.")["§15"]
    assert (block.heading, block.text) == ("§ 15 Wiederholung von Prüfungen", "Text.")


def test_section_with_letter() -> None:  # T-U-06
    assert blocks("§ 15a Freiversuch\nText.")["§15a"].label == "§ 15a"


def test_title_on_the_next_line() -> None:  # T-U-07
    block = blocks("§ 7\nPrüfungsausschuss\n(1) Text.")["§7.1"]
    assert (block.heading, block.text) == ("§ 7 Prüfungsausschuss", "Text.")


def test_title_on_several_lines() -> None:  # T-U-07
    found = blocks("§ 27\nAnerkennung von Leistungen,\nAnrechnung von Zeiten\n\n(1) Text.")
    assert found["§27.1"].heading == "§ 27 Anerkennung von Leistungen, Anrechnung von Zeiten"


def test_only_first_line_is_title_if_nothing_separates_the_text() -> None:  # T-U-07
    block = blocks("§ 7\nZweck\nErster Satz.\nZweiter Satz.")["§7"]
    assert (block.heading, block.text) == ("§ 7 Zweck", "Erster Satz. Zweiter Satz.")


@pytest.mark.parametrize(
    "line",
    ["§ 12 Abs. 3 gilt.", "§ 12 Absatz 3.", "§ 64 SHSG gilt.", "§ 12 gilt.", "nach § 12 Abs. 3"],
)
def test_reference_is_no_section(line: str) -> None:  # T-U-08
    assert detect(f"§ 1 Zweck\nEs gilt\n{line}").section_numbers == ("§1",)


def test_paragraph_at_line_start() -> None:  # T-U-09
    assert blocks("§ 15 Titel\n(1) Eins.\n(2) Zwei.")["§15.2"].text == "Zwei."


def test_number_inside_a_line_starts_no_paragraph() -> None:  # T-U-10
    assert list(blocks("§ 1 Titel\n(1) siehe (2) oben.")) == ["§1.1"]


def test_text_before_first_paragraph() -> None:  # FR-CH-04
    assert list(blocks("§ 1 Titel\nEinleitung.\n(1) Eins.")) == ["§1.0", "§1.1"]


def test_items_stay_in_their_paragraph() -> None:  # T-U-11
    found = blocks("§ 1 Titel\n(1) Dazu gehören\n1. Hausarbeiten,\na) lange\nTexte\n2. Klausuren.")
    assert found["§1.1"].text == "Dazu gehören\n1. Hausarbeiten,\na) lange Texte\n2. Klausuren."


def test_wrapped_ordinal_is_no_item() -> None:  # T-U-11
    assert "\n" not in blocks("§ 1 Titel\n(1) bis zum Ende des\n3. Semesters.")["§1.1"].text


def test_omitted_paragraph() -> None:  # T-U-12
    structure = detect("§ 1 Titel\n(1) Eins.\n(2) (weggefallen)\n(3) Drei.")
    assert [block.path for block in structure.blocks] == ["§1.1", "§1.3"]
    assert structure.omitted == ("§1.2",)
    assert structure.warnings == ()


def test_annex_is_skipped() -> None:  # T-U-13
    lines = [Line("§ 1 Titel", 1), Line("Text.", 1), Line("Anlage 1: Noten", 2), Line("1,0", 3)]
    structure = detect_structure(lines)
    assert [block.text for block in structure.blocks] == ["Text."]
    assert [(a.title, a.page_from, a.page_to) for a in structure.annexes] == [
        ("Anlage 1: Noten", 2, 3)
    ]


def test_wrapped_annex_reference_is_no_annex() -> None:  # T-U-13
    assert blocks("§ 1 Titel\nNoten siehe\nAnlage 1.")["§1"].text == "Noten siehe Anlage 1."


def test_group_heading_does_not_end_up_in_the_text() -> None:
    found = blocks("§ 1 Zweck\nText.\nAbschnitt II - Organe\n§ 2 Ausschuss\nText.")
    assert found["§1"].text == "Text."


def test_preamble_and_pages() -> None:
    lines = [Line("Der Senat beschließt:", 1), Line("§ 1 Titel", 1), Line("A", 1), Line("B", 2)]
    preamble, section = detect_structure(lines).blocks
    assert preamble.path == "praeambel"
    assert (section.page_at(0), section.page_at(2)) == (1, 2)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nach § 12 Abs. 3", ("§12.3",)),
        ("nach § 12 Absatz 3 Satz 1 und § 4a", ("§12.3", "§4a")),
        ("§ 5, § 5", ("§5",)),
        ("nach § 32 VwVfG", ()),
        ("§ 64 Absatz 3 Nummer 1 bis 19 Saarländisches Hochschulgesetz", ()),
        ("§ 64 Absatz 1 Satz 1 des Saarländischen Hochschulgesetzes", ()),
        ("§ 77 Absatz 10 SHSG und § 3", ("§3",)),
    ],
)
def test_references(text: str, expected: tuple[str, ...]) -> None:  # T-U-14
    assert extract_references(text) == expected
