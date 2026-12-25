"""Stand-in services: they return prepared values and remember how they were called."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone

from fundstelle.config import Settings
from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    AnswerStatus,
    Citation,
    ErrorCode,
    Notice,
    NoticeType,
    RetrievalHit,
    Statement,
    StatementKind,
    TermNote,
    Timings,
    TopicRef,
)
from fundstelle.domain.content import Contact, Topic
from fundstelle.domain.errors import UnknownTopicError
from fundstelle.domain.models import DocumentInfo, Retriever, SearchHit, Section, StoredDocument
from fundstelle.domain.questions import checked_question
from fundstelle.domain.reports import AnswerReport, ReportReason
from fundstelle.services.container import Services

QUESTION = "Wie oft darf ich eine Prüfung wiederholen?"


def document(doc_key: str, *, active: bool = True, sections: int = 3) -> StoredDocument:
    info = DocumentInfo(
        doc_key=doc_key,
        doc_type=doc_key.partition("-")[0],
        title=f"Voller Titel {doc_key}",
        short_title=f"Kurztitel {doc_key}",
        version_label="Fassung vom 14.07.2026",
        valid_from=date(2026, 10, 1),
        source_sha256="0" * 64,
        source_url="https://example.org/ordnung.pdf",
        applies_to="Alle Studiengänge",
        transition_section_id=f"{doc_key}:§33",
    )
    return StoredDocument(info, active, sections)


def section(section_id: str, position: int = 1, refs: tuple[str, ...] = ()) -> Section:
    path = section_id.partition(":")[2]
    number, _, paragraph = path.removeprefix("§").partition("~")[0].partition(".")
    label = f"§ {number}" + (f" Abs. {paragraph}" if paragraph else "")
    return Section(
        section_id=section_id,
        path=path,
        label=label,
        heading_path=f"RPO > {label}",
        position=position,
        page_from=9,
        page_to=10,
        text="Text der Ordnung.",
        search_text="Suchtext, der nicht nach außen geht",
        refs=refs,
    )


DOCUMENTS = (document("spo-2026"), document("rpo-2026"), document("rpo-2021", active=False))
SECTIONS = (
    section("rpo-2026:§12.1", 1),
    section("rpo-2026:§12.2~1", 2),
    section("rpo-2026:§23.1", 3, refs=("§12", "§12.1", "§12.2", "§99.3")),
    section("rpo-2021:§23.1", 1),
)


def citation(section_id: str) -> Citation:
    return Citation(
        section_id=section_id,
        label=section(section_id).label,
        document_title="Rahmenprüfungsordnung",
        document_short_title="RPO",
        version_label="Fassung vom 14.07.2026",
        valid_from=date(2026, 10, 1),
    )


def hit(rank: int, section_id: str = "rpo-2026:§23.1", number: int | None = None) -> RetrievalHit:
    found = SearchHit(section_id, rank, 0.0325, 2, 0.081, 1, 0.874)
    return RetrievalHit(found, "§ 23 Abs. 1", "RPO", number)


ANSWERED = Answer(
    status=AnswerStatus.ANSWERED,
    retriever=Retriever.HYBRID,
    hits=(hit(1, number=1), *(hit(rank) for rank in range(2, 13))),
    timings=Timings(retrieval=120, llm=14800, total=14950),
    statements=(
        Statement("Eine Prüfung kann zweimal wiederholt werden.", StatementKind.ANSWER, (0,)),
        Statement("Das geht innerhalb von zwei Semestern.", StatementKind.DEADLINE, (0, 1)),
    ),
    citations=(citation("rpo-2026:§23.1"), citation("rpo-2026:§23.2~1")),
    removed_statements=1,
    truncated_statements=2,
    topic=TopicRef("failed_exam", "Prüfung nicht bestanden"),
    notices=(
        Notice(NoticeType.HIGH_STAKES, "Lass dich beraten."),
        Notice(NoticeType.APPLIES_TO, "Gilt für alle.", "rpo-2026:§33"),
    ),
    contacts=(
        Contact("exam_office", "Prüfungsamt", "Amt", "https://example.org", date(2027, 1, 15)),
    ),
    terms=(
        TermNote("Fehlversuch", "Zählt als nicht bestanden.", "RPO § 23", "rpo-2026:§23.1"),
        TermNote("unverzüglich", "Ohne Zögern.", "§ 121 BGB", source_url="https://example.org/b"),
    ),
    model="fake",
    prompt_version="answer_v1",
)
ABSTAINED = replace(
    ANSWERED,
    status=AnswerStatus.ABSTAINED,
    timings=Timings(retrieval=100, total=101),
    statements=(),
    citations=(),
    removed_statements=0,
    terms=(),
    abstain_reason=AbstainReason.NO_RELEVANT_SECTION,
    nearest_sections=(citation("rpo-2026:§12.1"), citation("rpo-2026:§23.1")),
    model=None,
    prompt_version=None,
)
ERROR = replace(
    ABSTAINED,
    status=AnswerStatus.ERROR,
    abstain_reason=None,
    nearest_sections=(),
    error_code=ErrorCode.MODEL_TIMEOUT,
)


class FakeAsk:
    def __init__(self, result: Answer | Exception = ANSWERED) -> None:
        self.result = result
        self.calls: list[tuple[str, str | None, str | None]] = []

    def ask(
        self, question: str, *, topic: str | None = None, request_id: str | None = None
    ) -> Answer:
        self.calls.append((question, topic, request_id))
        checked_question(question, 8, 500)
        if topic not in {None, "failed_exam"}:
            raise UnknownTopicError("Diese Lebenslage gibt es nicht.")
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeSearch:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, Retriever]] = []

    def search(self, question: str, retriever: Retriever = Retriever.HYBRID) -> list[SearchHit]:
        self.calls.append((question, retriever))
        if self.error:
            raise self.error
        lexical = {} if retriever is Retriever.VECTOR else {"lexical_rank": 1, "lexical_score": 0.1}
        vector = {} if retriever is Retriever.LEXICAL else {"vector_rank": 1, "cosine": 0.9}
        return [
            SearchHit(found.section_id, rank, 0.03, **lexical, **vector)
            for rank, found in enumerate(SECTIONS, 1)
        ]


class FakeDocuments:
    def __init__(
        self, documents: Sequence[StoredDocument] = DOCUMENTS, error: Exception | None = None
    ) -> None:
        self.documents = documents
        self.error = error

    def list_documents(self, *, include_inactive: bool) -> list[StoredDocument]:
        if self.error:
            raise self.error
        return [found for found in self.documents if include_inactive or found.is_active]

    def sections_of(self, doc_key: str) -> list[Section]:
        return [found for found in SECTIONS if found.section_id.startswith(f"{doc_key}:")]

    def get_sections(self, section_ids: Sequence[str]) -> list[Section]:
        if self.error:
            raise self.error
        known = {found.section_id: found for found in SECTIONS}
        return [known[section_id] for section_id in section_ids if section_id in known]


class FakeEmbeddings:
    def __init__(self, *missing: str) -> None:
        self._missing = missing

    def missing(self, model_name: str) -> dict[str, str]:
        return dict.fromkeys(self._missing, "Suchtext")


class FakeEmbedder:
    model_name = "test-model"


class FakeCatalog:
    def topics(self) -> list[Topic]:
        return [
            Topic("sick", "Krank am Prüfungstag", "Rücktritt, Attest", True, examples=("Krank?",)),
            Topic("failed_exam", "Prüfung nicht bestanden", section_paths=("rpo:§23",)),
        ]


class FakeReports:
    """Knows the answers to the given requests and keeps reports like the table does."""

    def __init__(self, *known: str, error: Exception | None = None) -> None:
        self._known = known
        self._error = error
        self.stored: list[AnswerReport] = []

    def add(self, request_id: str, reason: ReportReason) -> bool:
        if self._error:
            raise self._error
        if request_id not in self._known:
            return False
        if (request_id, reason) not in [(r.request_id, r.reason) for r in self.stored]:
            self.stored.append(report(len(self.stored) + 1, request_id, reason))
        return True

    def list_reports(self, *, include_closed: bool) -> list[AnswerReport]:
        return [r for r in self.stored if include_closed or r.resolved_at is None]

    def close(self, report_id: int) -> bool:
        for index, found in enumerate(self.stored):
            if found.id == report_id:
                self.stored[index] = replace(found, resolved_at=datetime(2027, 1, 16, tzinfo=UTC))
                return True
        return False

    def prune(self, days: int) -> int:
        closed = [r for r in self.stored if r.resolved_at]
        self.stored = [r for r in self.stored if not r.resolved_at]
        return len(closed)


def report(number: int, request_id: str, reason: ReportReason) -> AnswerReport:
    return AnswerReport(
        id=number,
        created_at=datetime(2027, 1, 15, 13, 30, tzinfo=timezone(timedelta(hours=1))),
        request_id=request_id,
        reason=reason,
        answer_status=AnswerStatus.ANSWERED,
        section_ids=("rpo-2026:§23.1", "rpo-2026:§12.1"),
        model="fake",
        prompt_version="answer_v1",
        resolved_at=None,
    )


def services(**parts: object) -> Services:
    """Stand-ins for all services; `parts` replaces some of them."""
    defaults = {
        "settings": Settings(_env_file=None, env="local", llm_mode="fake"),
        "ask": FakeAsk(),
        "search": FakeSearch(),
        "documents": FakeDocuments(),
        "embeddings": FakeEmbeddings(),
        "embedder": FakeEmbedder(),
        "catalog": FakeCatalog(),
        "query_log": None,
        "reports": FakeReports("c0ffee12"),
    }
    return Services(**defaults | parts)
