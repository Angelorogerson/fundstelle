"""An answer and its parts (05, sections 3 to 8). The JSON of the API (08) follows these types."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from fundstelle.domain.content import Contact
from fundstelle.domain.models import Retriever, SearchHit


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"
    ERROR = "error"


class AbstainReason(StrEnum):
    NO_RELEVANT_SECTION = "no_relevant_section"
    MODEL_DECLINED = "model_declined"
    INSUFFICIENT_CITATIONS = "insufficient_citations"
    SECTION_BLOCKED = "section_blocked"


class ErrorCode(StrEnum):
    MODEL_UNAVAILABLE = "model_unavailable"
    MODEL_TIMEOUT = "model_timeout"
    INVALID_MODEL_OUTPUT = "invalid_model_output"
    QUOTA_EXHAUSTED = "quota_exhausted"
    NO_RECORDING = "no_recording"


class StatementKind(StrEnum):
    ANSWER = "answer"
    CONDITION = "condition"
    DEADLINE = "deadline"
    RESPONSIBLE = "responsible"
    CONSEQUENCE = "consequence"


class NoticeType(StrEnum):
    HIGH_STAKES = "high_stakes"
    APPLIES_TO = "applies_to"


@dataclass(frozen=True)
class Statement:
    text: str
    kind: StatementKind
    citation_indexes: tuple[int, ...]
    """Positions in `Answer.citations`, counted from 0. Never empty."""


@dataclass(frozen=True)
class Citation:
    """A section as evidence or as a nearest section. Its link is `/sections/{section_id}`."""

    section_id: str
    label: str
    document_title: str
    document_short_title: str
    version_label: str
    valid_from: date


@dataclass(frozen=True)
class RetrievalHit:
    hit: SearchHit
    label: str
    document_short_title: str
    context_number: int | None = None
    """The number the model saw for this section; None if it was not in the context."""


@dataclass(frozen=True)
class TopicRef:
    key: str
    title: str


@dataclass(frozen=True)
class Notice:
    type: NoticeType
    text: str
    section_id: str | None = None
    """Section to link to, for example the transitional provisions."""


@dataclass(frozen=True)
class TermNote:
    """An explained term that occurs in the statements (FR-HI-06)."""

    term: str
    explanation: str
    source_label: str
    source_section_id: str | None = None
    source_url: str | None = None


@dataclass(frozen=True)
class Timings:
    """Milliseconds, measured with a monotonic clock. `llm` sums up both attempts."""

    retrieval: int
    total: int
    llm: int | None = None


@dataclass(frozen=True)
class Answer:
    """Result of one question. Which fields are filled depends on the status (05, section 6)."""

    status: AnswerStatus
    retriever: Retriever
    hits: tuple[RetrievalHit, ...]
    timings: Timings
    statements: tuple[Statement, ...] = ()
    citations: tuple[Citation, ...] = ()
    removed_statements: int = 0
    truncated_statements: int = 0
    downgraded_deadlines: int = 0
    abstain_reason: AbstainReason | None = None
    nearest_sections: tuple[Citation, ...] = ()
    error_code: ErrorCode | None = None
    topic: TopicRef | None = None
    notices: tuple[Notice, ...] = ()
    contacts: tuple[Contact, ...] = ()
    terms: tuple[TermNote, ...] = ()
    model: str | None = None
    prompt_version: str | None = None
    is_recording: bool = False
