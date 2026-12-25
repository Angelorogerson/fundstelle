"""From domain types to the JSON of the API."""

from collections.abc import Sequence
from urllib.parse import quote

from fundstelle.api.schemas import (
    AskResponse,
    CitationItem,
    ContactItem,
    DocumentItem,
    HitItem,
    NoticeItem,
    ReferenceItem,
    Retrieval,
    SectionResponse,
    StatementItem,
    TermItem,
    TopicRefItem,
)
from fundstelle.domain.answer import Answer, Citation, Notice, RetrievalHit, TermNote, Timings
from fundstelle.domain.models import Section, StoredDocument

DISCLAIMER = "Keine verbindliche Auskunft. Maßgeblich ist der Originaltext."
MAX_HITS = 10


def ask_response(answer: Answer) -> AskResponse:
    return AskResponse(
        answer_status=answer.status,
        statements=[StatementItem.model_validate(item) for item in answer.statements],
        citations=[_citation(item) for item in answer.citations],
        removed_statements=answer.removed_statements,
        downgraded_deadlines=answer.downgraded_deadlines,
        topic=TopicRefItem.model_validate(answer.topic) if answer.topic else None,
        notices=[_notice(item) for item in answer.notices],
        contacts=[ContactItem.model_validate(item) for item in answer.contacts],
        terms=[_term(item) for item in answer.terms],
        abstain_reason=answer.abstain_reason,
        nearest_sections=[_citation(item) for item in answer.nearest_sections],
        error_code=answer.error_code,
        retrieval=Retrieval(
            retriever=answer.retriever, hits=[hit_item(hit) for hit in answer.hits[:MAX_HITS]]
        ),
        timings_ms=timings_ms(answer.timings),
        model=answer.model,
        prompt_version=answer.prompt_version,
        disclaimer=DISCLAIMER,
    )


def hit_item(found: RetrievalHit) -> HitItem:
    hit = found.hit
    return HitItem(
        rank=hit.rank,
        section_id=hit.section_id,
        label=found.label,
        document_short_title=found.document_short_title,
        lexical_rank=hit.lexical_rank,
        lexical_score=hit.lexical_score,
        vector_rank=hit.vector_rank,
        cosine=hit.cosine,
        rrf_score=hit.score,
        in_context=found.context_number is not None,
        context_number=found.context_number,
    )


def timings_ms(timings: Timings) -> dict[str, int]:
    """`llm` is absent if the model was not called (05, section 7)."""
    values = {"retrieval": timings.retrieval, "llm": timings.llm, "total": timings.total}
    return {name: value for name, value in values.items() if value is not None}


def document_item(document: StoredDocument) -> DocumentItem:
    info = document.info
    return DocumentItem(
        doc_key=info.doc_key,
        doc_type=info.doc_type,
        title=info.title,
        short_title=info.short_title,
        version_label=info.version_label,
        valid_from=info.valid_from,
        section_count=document.section_count,
        source_url=info.source_url,
        applies_to=info.applies_to,
        transition_section_id=info.transition_section_id,
    )


def section_response(
    section: Section, document: StoredDocument, neighbours: Sequence[Section]
) -> SectionResponse:
    """`neighbours` are all sections of the document, to resolve references."""
    info = document.info
    return SectionResponse(
        section_id=section.section_id,
        path=section.path,
        label=section.label,
        heading_path=section.heading_path,
        position=section.position,
        page_from=section.page_from,
        page_to=section.page_to,
        text=section.text,
        char_count=section.char_count,
        refs=[_reference(path, neighbours) for path in section.refs],
        doc_key=info.doc_key,
        document_title=info.title,
        document_short_title=info.short_title,
        document_is_active=document.is_active,
        version_label=info.version_label,
        valid_from=info.valid_from,
        source_url=info.source_url,
        applies_to=info.applies_to,
    )


def _reference(path: str, sections: Sequence[Section]) -> ReferenceItem:
    """A reference to a whole paragraph leads to its first section."""
    parts = (f"{path}.", f"{path}~")
    found = next((s for s in sections if s.path == path or s.path.startswith(parts)), None)
    number, _, paragraph = path.removeprefix("§").partition(".")
    label = f"§ {number} Abs. {paragraph}" if paragraph else f"§ {number}"
    return ReferenceItem(path=path, label=label, section_id=found.section_id if found else None)


def _section_url(section_id: str) -> str:
    return f"/sections/{quote(section_id, safe=':')}"


def _citation(citation: Citation) -> CitationItem:
    return CitationItem(
        section_id=citation.section_id,
        document_title=citation.document_title,
        version_label=citation.version_label,
        valid_from=citation.valid_from,
        label=citation.label,
        url=_section_url(citation.section_id),
    )


def _notice(notice: Notice) -> NoticeItem:
    link = _section_url(notice.section_id) if notice.section_id else None
    return NoticeItem(type=notice.type, text=notice.text, link=link)


def _term(note: TermNote) -> TermItem:
    source = _section_url(note.source_section_id) if note.source_section_id else note.source_url
    return TermItem(
        term=note.term,
        explanation=note.explanation,
        source_label=note.source_label,
        source_url=source,
    )
