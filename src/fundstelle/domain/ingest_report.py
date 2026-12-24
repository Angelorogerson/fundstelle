"""Check an ingested document before it is stored (FR-CH-12)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from fundstelle.domain.models import DocumentInfo, Section, Structure
from fundstelle.domain.structure import count_characters

MIN_COVERAGE = 0.98


@dataclass(frozen=True)
class IngestReport:
    pages: int
    structure: Structure
    sections: tuple[Section, ...]
    coverage: float
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def divided(self) -> int:
        return len({s.path.partition("~")[0] for s in self.sections if "~" in s.path})


def build_report(
    pages: int, structure: Structure, sections: Sequence[Section], max_chars: int
) -> IngestReport:
    errors: list[str] = []
    if not structure.section_numbers:
        errors.append("Kein Paragraf gefunden")
    for section_id, count in Counter(s.section_id for s in sections).items():
        if count > 1:
            errors.append(f"{section_id}: Kennung kommt {count}-mal vor")
    for section in sections:
        if not section.text.strip():
            errors.append(f"{section.label}: Abschnitt ist leer")
        if section.char_count > max_chars:
            errors.append(
                f"{section.label}: {section.char_count} Zeichen, erlaubt sind {max_chars}"
            )
    stored = sum(count_characters(s.text) for s in sections if s.path.startswith("§"))
    coverage = stored / structure.body_chars if structure.body_chars else 0.0
    if structure.section_numbers and coverage < MIN_COVERAGE:
        errors.append(f"Abdeckung {_percent(coverage)} liegt unter {_percent(MIN_COVERAGE)}")
    return IngestReport(
        pages, structure, tuple(sections), coverage, tuple(errors), structure.warnings
    )


def format_report(info: DocumentInfo, report: IngestReport, result: str) -> str:
    structure = report.structure
    annexes = "".join(
        f" ({annex.title}, S. {annex.page_from}-{annex.page_to})" for annex in structure.annexes
    )
    lines = [
        f'Dokument {info.doc_key} "{info.short_title}" ({info.version_label})',
        f"Seiten {report.pages} | Paragrafen {len(structure.section_numbers)}"
        f" | Abschnitte {len(report.sections)} | geteilt {report.divided}"
        f" | weggefallen {len(structure.omitted)}"
        f" | Anlagen übersprungen {len(structure.annexes)}{annexes}",
    ]
    if report.sections:
        lengths = [section.char_count for section in report.sections]
        lines.append(
            f"Abdeckung {_percent(report.coverage)} | Längster Abschnitt {max(lengths)} Zeichen"
            f" | Kürzester {min(lengths)} Zeichen"
        )
    lines += [f"Warnung: {warning}" for warning in report.warnings]
    if info.applies_to is None:
        lines.append("Warnung: Geltungshinweis fehlt (--applies-to)")
    if info.transition_section_id is None:
        lines.append("Warnung: Übergangsbestimmung fehlt (--transition-path)")
    lines += [f"Fehler: {error}" for error in report.errors]
    lines.append(f"Ergebnis: {result}")
    return "\n".join(lines)


def _percent(value: float) -> str:
    return f"{value * 100:.1f} %".replace(".", ",")
