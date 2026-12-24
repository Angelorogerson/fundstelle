"""DocumentRepository on PostgreSQL."""

import uuid
from collections.abc import Sequence
from dataclasses import fields

from sqlalchemy import Engine, delete, select, update
from sqlalchemy.orm import Session

from fundstelle.adapters.db.models import DocumentRow, SectionRow
from fundstelle.domain.errors import InvalidDocumentError, UnknownDocumentError
from fundstelle.domain.models import DocumentInfo, Section, StoredDocument
from fundstelle.ports.repositories import SaveResult

_INFO_FIELDS = tuple(field.name for field in fields(DocumentInfo))


class SqlDocumentRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(
        self, info: DocumentInfo, sections: Sequence[Section], *, activate: bool
    ) -> SaveResult:
        with Session(self._engine) as session, session.begin():
            row = session.scalar(
                select(DocumentRow).where(DocumentRow.doc_key == info.doc_key).with_for_update()
            )
            if row is None:
                if activate:
                    _deactivate(session, info.doc_type)
                row = DocumentRow(id=uuid.uuid4(), is_active=activate)
                result = SaveResult.CREATED
            else:
                if row.source_sha256 != info.source_sha256:
                    raise InvalidDocumentError(
                        f"{info.doc_key} ist mit einer anderen Datei gespeichert."
                        " Eine neue Fassung braucht eine neue Kennung"
                    )
                if _to_info(row) == info and _load_sections(session, row.id) == list(sections):
                    return SaveResult.UNCHANGED
                session.execute(delete(SectionRow).where(SectionRow.document_id == row.id))
                result = SaveResult.UPDATED
            for name in _INFO_FIELDS:
                setattr(row, name, getattr(info, name))
            row.section_count = len(sections)
            session.add(row)
            session.flush()
            session.add_all(_to_row(row.id, section) for section in sections)
        return result

    def activate(self, doc_key: str) -> None:
        with Session(self._engine) as session, session.begin():
            row = _require(session, doc_key)
            _deactivate(session, row.doc_type)
            session.execute(
                update(DocumentRow).where(DocumentRow.id == row.id).values(is_active=True)
            )

    def list_documents(self, *, include_inactive: bool) -> list[StoredDocument]:
        query = select(DocumentRow).order_by(DocumentRow.doc_key)
        if not include_inactive:
            query = query.where(DocumentRow.is_active)
        with Session(self._engine) as session:
            return [
                StoredDocument(_to_info(row), row.is_active, row.section_count)
                for row in session.scalars(query)
            ]

    def sections_of(self, doc_key: str) -> list[Section]:
        with Session(self._engine) as session:
            return _load_sections(session, _require(session, doc_key).id)

    def get_sections(self, section_ids: Sequence[str]) -> list[Section]:
        """Return known sections in the requested order."""
        with Session(self._engine) as session:
            rows = session.scalars(select(SectionRow).where(SectionRow.section_id.in_(section_ids)))
            found = {row.section_id: _to_section(row) for row in rows}
        return [found[section_id] for section_id in section_ids if section_id in found]


def _require(session: Session, doc_key: str) -> DocumentRow:
    row = session.scalar(select(DocumentRow).where(DocumentRow.doc_key == doc_key))
    if row is None:
        raise UnknownDocumentError(f"Dokument {doc_key} ist nicht gespeichert")
    return row


def _deactivate(session: Session, doc_type: str) -> None:
    session.execute(
        update(DocumentRow)
        .where(DocumentRow.doc_type == doc_type, DocumentRow.is_active)
        .values(is_active=False)
    )


def _load_sections(session: Session, document_id: uuid.UUID) -> list[Section]:
    query = (
        select(SectionRow)
        .where(SectionRow.document_id == document_id)
        .order_by(SectionRow.position)
    )
    return [_to_section(row) for row in session.scalars(query)]


def _to_info(row: DocumentRow) -> DocumentInfo:
    return DocumentInfo(**{name: getattr(row, name) for name in _INFO_FIELDS})


def _to_row(document_id: uuid.UUID, section: Section) -> SectionRow:
    return SectionRow(
        document_id=document_id,
        section_id=section.section_id,
        path=section.path,
        label=section.label,
        heading_path=section.heading_path,
        position=section.position,
        page_from=section.page_from,
        page_to=section.page_to,
        text=section.text,
        search_text=section.search_text,
        refs=list(section.refs),
        char_count=section.char_count,
    )


def _to_section(row: SectionRow) -> Section:
    return Section(
        section_id=row.section_id,
        path=row.path,
        label=row.label,
        heading_path=row.heading_path,
        position=row.position,
        page_from=row.page_from,
        page_to=row.page_to,
        text=row.text,
        search_text=row.search_text,
        refs=tuple(row.refs),
    )
