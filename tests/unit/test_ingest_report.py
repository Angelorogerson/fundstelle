"""T-U-21 and T-U-22: report (FR-CH-12)."""

from dataclasses import replace

from fundstelle.domain.chunking import chunk_blocks
from fundstelle.domain.ingest_report import IngestReport, build_report
from fundstelle.domain.models import Line, Section, Structure
from fundstelle.domain.structure import detect_structure


def prepare(text: str) -> tuple[Structure, list[Section]]:
    structure = detect_structure([Line(line, 1) for line in text.splitlines()])
    return structure, chunk_blocks(structure.blocks, "spo-2023", "PO", 1200)


def report(text: str) -> IngestReport:
    structure, sections = prepare(text)
    return build_report(1, structure, sections, 1200)


def test_complete_document_is_ok() -> None:
    result = report("§ 1 Titel\n(1) Eins.\n(2) Zwei.")
    assert result.ok
    assert result.coverage == 1


def test_errors() -> None:  # T-U-21
    structure, sections = prepare("§ 1 Titel\n(1) " + "x" * 97 + "\n(2) abc")
    duplicate = build_report(1, structure, [*sections, sections[0]], 1200)
    assert "kommt 2-mal vor" in duplicate.errors[0]
    empty = build_report(1, structure, [sections[0], replace(sections[1], text=" ")], 1200)
    assert any("ist leer" in error for error in empty.errors)
    assert any("Abdeckung 97,0 %" in error for error in empty.errors)
    too_long = build_report(1, structure, sections, 50)
    assert any("97 Zeichen" in error for error in too_long.errors)


def test_document_without_sections_is_an_error() -> None:  # T-U-21
    assert report("Nur Text.").errors == ("Kein Paragraf gefunden",)


def test_warnings() -> None:  # T-U-22
    result = report("§ 2 Titel\n(1) A.\n(2) B.\n(4) D.\n§ 1 Titel\nText.")
    assert result.ok
    assert "Absatz 3 erwartet, 4 gefunden" in result.warnings[0]
    assert "steigt nicht" in result.warnings[1]
