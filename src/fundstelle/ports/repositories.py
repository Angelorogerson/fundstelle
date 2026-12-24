"""Document repository."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Protocol

from fundstelle.domain.models import DocumentInfo, Section, StoredDocument


class SaveResult(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


class DocumentRepository(Protocol):
    def save(
        self, info: DocumentInfo, sections: Sequence[Section], *, activate: bool
    ) -> SaveResult:
        """Store a document with its sections in one transaction.

        `activate` applies to new documents only. A file that differs from the stored one
        is rejected with InvalidDocumentError, because a new version needs a new key.
        """
        ...

    def activate(self, doc_key: str) -> None: ...

    def list_documents(self, *, include_inactive: bool) -> list[StoredDocument]: ...

    def sections_of(self, doc_key: str) -> list[Section]: ...

    def get_sections(self, section_ids: Sequence[str]) -> list[Section]: ...
