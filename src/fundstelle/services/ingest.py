"""Ingest a document: read, clean, detect structure, chunk, check, store (US-08)."""

from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from fundstelle.domain.chunking import chunk_blocks
from fundstelle.domain.cleaning import clean_pages
from fundstelle.domain.errors import InvalidDocumentError
from fundstelle.domain.ingest_report import IngestReport, build_report
from fundstelle.domain.models import DocumentInfo
from fundstelle.domain.structure import detect_structure
from fundstelle.ports.documents import PdfReader
from fundstelle.ports.repositories import DocumentRepository, SaveResult


@dataclass(frozen=True)
class IngestRequest:
    path: Path
    doc_key: str
    title: str
    short_title: str
    version_label: str
    valid_from: date
    source_url: str | None = None
    applies_to: str | None = None
    transition_path: str | None = None
    activate: bool = True
    dry_run: bool = False


@dataclass(frozen=True)
class IngestOutcome:
    info: DocumentInfo
    report: IngestReport
    saved: SaveResult | None
    """None if nothing was stored: a dry run or a report with errors."""


class IngestService:
    def __init__(
        self, reader: PdfReader, repository: DocumentRepository, max_section_chars: int
    ) -> None:
        self._reader = reader
        self._repository = repository
        self._max_chars = max_section_chars

    def ingest(self, request: IngestRequest) -> IngestOutcome:
        info = DocumentInfo(
            doc_key=request.doc_key,
            doc_type=request.doc_key.split("-")[0],
            title=request.title,
            short_title=request.short_title,
            version_label=request.version_label,
            valid_from=request.valid_from,
            source_sha256=self._reader.checksum(request.path),
            source_url=request.source_url,
            applies_to=request.applies_to,
        )
        pages = self._reader.read_pages(request.path)
        structure = detect_structure(clean_pages(pages))
        sections = chunk_blocks(structure.blocks, info.doc_key, info.short_title, self._max_chars)
        if request.transition_path is not None:
            section_id = f"{info.doc_key}:{request.transition_path}"
            if section_id not in {section.section_id for section in sections}:
                raise InvalidDocumentError(f"Übergangsbestimmung {section_id} gibt es nicht")
            info = replace(info, transition_section_id=section_id)
        report = build_report(len(pages), structure, sections, self._max_chars)
        saved = None
        if report.ok and not request.dry_run:
            saved = self._repository.save(info, sections, activate=request.activate)
        return IngestOutcome(info, report, saved)
