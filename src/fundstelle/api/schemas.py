"""JSON of the API (08). Field names are part of the contract."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from fundstelle.domain.answer import (
    AbstainReason,
    AnswerStatus,
    ErrorCode,
    NoticeType,
    StatementKind,
)
from fundstelle.domain.models import Retriever
from fundstelle.domain.reports import ReportReason

NO_NUL = r"^[^\x00]*$"
"""PostgreSQL rejects this character in every text."""

type PlainText = Annotated[str, StringConstraints(pattern=NO_NUL)]
type TimingsMs = Annotated[
    dict[str, int], Field(description="retrieval, total und nach einem Modellaufruf llm")
]


class AskRequest(BaseModel):
    question: PlainText = Field(description="8 bis 500 Zeichen ohne Leerraum am Rand")
    topic: PlainText | None = Field(default=None, description="Schlüssel einer Lebenslage")


class Item(BaseModel):
    """Can be filled from the domain type with the same fields."""

    model_config = ConfigDict(from_attributes=True)


class StatementItem(Item):
    text: str
    kind: StatementKind
    citation_indexes: list[int]


class CitationItem(BaseModel):
    section_id: str
    document_title: str
    version_label: str
    valid_from: date
    label: str
    url: str


class TopicRefItem(Item):
    key: str
    title: str


class NoticeItem(BaseModel):
    type: NoticeType
    text: str
    link: str | None


class ContactItem(Item):
    key: str
    role: str
    unit: str
    url: str
    checked_at: date


class TermItem(BaseModel):
    term: str
    explanation: str
    source_label: str
    source_url: str | None


class HitItem(BaseModel):
    rank: int
    section_id: str
    label: str
    document_short_title: str
    lexical_rank: int | None
    lexical_score: float | None
    vector_rank: int | None
    cosine: float | None
    rrf_score: float
    in_context: bool
    context_number: int | None


class Retrieval(BaseModel):
    retriever: Retriever
    hits: list[HitItem]


class AskResponse(BaseModel):
    answer_status: AnswerStatus
    statements: list[StatementItem]
    citations: list[CitationItem]
    removed_statements: int
    downgraded_deadlines: int
    topic: TopicRefItem | None
    notices: list[NoticeItem]
    contacts: list[ContactItem]
    terms: list[TermItem]
    abstain_reason: AbstainReason | None
    nearest_sections: list[CitationItem]
    error_code: ErrorCode | None
    retrieval: Retrieval
    timings_ms: TimingsMs
    model: str | None
    prompt_version: str | None
    disclaimer: str


class SearchResponse(BaseModel):
    retriever: Retriever
    hits: list[HitItem]
    timings_ms: TimingsMs
    embedding_model: str


class TopicItem(Item):
    key: str
    title: str
    description: str
    high_stakes: bool
    examples: list[str]


class TopicsResponse(BaseModel):
    topics: list[TopicItem]


class DocumentItem(BaseModel):
    doc_key: str
    doc_type: str
    title: str
    short_title: str
    version_label: str
    valid_from: date
    section_count: int
    source_url: str | None
    applies_to: str | None
    transition_section_id: str | None


class DocumentsResponse(BaseModel):
    documents: list[DocumentItem]


class ReferenceItem(BaseModel):
    path: str
    label: str
    section_id: str | None


class SectionResponse(BaseModel):
    section_id: str
    path: str
    label: str
    heading_path: str
    position: int
    page_from: int
    page_to: int
    text: str
    char_count: int
    refs: list[ReferenceItem]
    doc_key: str
    document_title: str
    document_short_title: str
    document_is_active: bool
    version_label: str
    valid_from: date
    source_url: str | None
    applies_to: str | None


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class ReadyResponse(BaseModel):
    status: Literal["ready"] = "ready"
    documents: int
    sections: int
    embedding_model: str
    embeddings_complete: Literal[True] = True
    llm_mode: str


class ReportRequest(BaseModel):
    # Refused instead of ignored, so that nobody sends text by accident.
    model_config = ConfigDict(extra="forbid")

    request_id: PlainText = Field(description="Header X-Request-ID der gemeldeten Antwort")
    reason: ReportReason
