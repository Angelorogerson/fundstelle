"""T-U-01 to T-U-04: cleaning (FR-CH-08)."""

from fundstelle.domain.cleaning import clean_pages
from fundstelle.domain.models import PageText


def clean(*pages: str) -> list[str]:
    lines = clean_pages([PageText(number, text) for number, text in enumerate(pages, 1)])
    return [line.text for line in lines if line.text]


def test_repeated_header_is_removed_and_rare_line_stays() -> None:  # T-U-01
    pages = [
        ("Amtsblatt Nr. 7\n" if i < 4 else "") + ("Hinweis\n" if i < 2 else "") + f"Text {'x' * i}"
        for i in range(6)
    ]
    result = clean(*pages)
    assert "Amtsblatt Nr. 7" not in result
    assert result.count("Hinweis") == 2


def test_section_heading_at_page_start_is_no_header() -> None:  # T-U-01
    assert clean("§ 1\nA", "§ 2\nB", "§ 3\nC") == ["§ 1", "A", "§ 2", "B", "§ 3", "C"]


def test_page_numbers_are_removed() -> None:  # T-U-02
    assert clean("12\nText\nSeite 3 von 40\n- 7 -") == ["Text"]


def test_hyphenation() -> None:  # T-U-03
    assert clean("der Prüfungs-\nausschuss tagt") == ["der Prüfungsausschuss tagt"]
    assert clean("Bachelor-\nund Masterarbeit") == ["Bachelor-", "und Masterarbeit"]
    assert clean("im Bachelor-\nStudiengang") == ["im Bachelor-Studiengang"]


def test_hyphenation_across_pages() -> None:  # T-U-03
    assert clean("die Prüfungs-\n\n5", "\nordnung gilt") == ["die Prüfungsordnung gilt"]


def test_whitespace_is_normalised() -> None:  # T-U-04
    assert clean("  die   §§\u00a03 und 4 ") == ["die §§ 3 und 4"]


def test_contents_with_page_numbers_are_skipped() -> None:  # T-U-04
    text = "Inhaltsübersicht\n§ 1 Zweck ....... 3\n§ 2 Ziel …… 4\n§ 1 Zweck\nText"
    assert clean(text) == ["§ 1 Zweck", "Text"]


def test_contents_without_page_numbers_are_skipped() -> None:  # T-U-04
    text = (
        "Vorwort\nInhaltsverzeichnis:\n§ 1 Zweck\n§ 2 Ziel\nAnlage 1\n§ 1\nZweck\nText\n§ 2\nZiel"
    )
    assert clean(text) == ["Vorwort", "§ 1", "Zweck", "Text", "§ 2", "Ziel"]
