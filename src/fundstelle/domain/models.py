"""Domain types as frozen dataclasses."""

import re
from dataclasses import dataclass
from datetime import date

from fundstelle.domain.errors import InvalidDocumentError

DOC_KEY = re.compile(r"^[a-z]+-\d{4}[a-z]?$")


@dataclass(frozen=True)
class PageText:
    number: int
    text: str


@dataclass(frozen=True)
class Line:
    """A cleaned line; an empty text marks a blank line in the source."""

    text: str
    page: int


@dataclass(frozen=True)
class Block:
    """The text of one legal unit: a preamble, a section or one of its paragraphs.

    `page_marks` holds (offset in text, page) for every place where a new page starts.
    """

    path: str
    label: str
    heading: str
    text: str
    page_marks: tuple[tuple[int, int], ...]

    def page_at(self, offset: int) -> int:
        page = self.page_marks[0][1]
        for start, number in self.page_marks:
            if start > offset:
                break
            page = number
        return page


@dataclass(frozen=True)
class Annex:
    title: str
    page_from: int
    page_to: int


@dataclass(frozen=True)
class Structure:
    blocks: tuple[Block, ...]
    section_numbers: tuple[str, ...]
    omitted: tuple[str, ...]
    annexes: tuple[Annex, ...]
    warnings: tuple[str, ...]
    body_chars: int
    """Characters without whitespace that must reappear in the sections (FR-CH-12)."""


@dataclass(frozen=True)
class Section:
    section_id: str
    path: str
    label: str
    heading_path: str
    position: int
    page_from: int
    page_to: int
    text: str
    search_text: str
    refs: tuple[str, ...]

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass(frozen=True)
class SearchHit:
    section_id: str
    rank: int
    score: float
    direct: bool = False
    """True if the question named this section, so its place does not follow from the score."""


@dataclass(frozen=True)
class DocumentInfo:
    doc_key: str
    doc_type: str
    title: str
    short_title: str
    version_label: str
    valid_from: date
    source_sha256: str
    source_url: str | None = None
    applies_to: str | None = None
    transition_section_id: str | None = None

    def __post_init__(self) -> None:
        if not DOC_KEY.match(self.doc_key):
            raise InvalidDocumentError(
                f"Dokumentkennung '{self.doc_key}' ist ungültig, erwartet wird z. B. rpo-2026"
            )
        if self.doc_key.split("-")[0] != self.doc_type:
            raise InvalidDocumentError(
                f"Dokumentart '{self.doc_type}' passt nicht zur Kennung '{self.doc_key}'"
            )


@dataclass(frozen=True)
class StoredDocument:
    info: DocumentInfo
    is_active: bool
    section_count: int
