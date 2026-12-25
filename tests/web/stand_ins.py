"""Stand-ins for the services and prepared answers."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from fastapi.testclient import TestClient

from fundstelle.api.app import create_app
from fundstelle.config import Environment, Settings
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
)
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.models import (
    DocumentInfo,
    Retriever,
    SearchHit,
    Section,
    StoredDocument,
)
from fundstelle.domain.questions import checked_question
from fundstelle.domain.reports import ReportReason
from fundstelle.services.container import Services
from fundstelle.web.routes import install
from tests.web.page import Element, read_page

QUESTION = "Wie oft darf ich eine Prüfung wiederholen?"
HTMX = {"HX-Request": "true"}

RPO = DocumentInfo(
    doc_key="rpo-2026",
    doc_type="rpo",
    title="Rahmenprüfungsordnung der htw saar",
    short_title="RPO",
    version_label="Fassung vom 14.07.2026",
    valid_from=date(2026, 10, 1),
    source_sha256="0" * 64,
    source_url="https://example.org/rpo.pdf",
)
OLD_RPO = replace(
    RPO, doc_key="rpo-2022", version_label="Fassung vom 09.11.2022", valid_from=date(2023, 4, 1)
)
TOPICS = (
    Topic(
        key="failed_exam",
        title="Prüfung nicht bestanden",
        description="Wiederholung, Versuche, Fristen",
        examples=(QUESTION, "Bis wann muss ich die Prüfung wiederholen?"),
    ),
    Topic(key="illness", title="Krank vor oder am Prüfungstag", examples=("Was muss ich tun?",)),
)
TERMS = (
    Term(
        term="Fehlversuch",
        variants=("Fehlversuche", "Fehlversuchen"),
        explanation="Ein Prüfungsversuch, der als nicht bestanden zählt.",
        source_section_id="rpo-2026:§23.1",
    ),
    Term(
        term="unverzüglich",
        variants=(),
        explanation="Ohne schuldhaftes Zögern.",
        source_label="§ 121 Abs. 1 BGB",
        source_url="https://www.gesetze-im-internet.de/bgb/__121.html",
    ),
)
CONTACT = Contact(
    key="exam_office",
    role="Prüfungsamt",
    unit="Studierendenservice",
    url="https://example.org/pruefungsamt",
    checked_at=date(2026, 12, 20),
)
EXAMPLES = (QUESTION, "Wie hoch ist die Semestergebühr?")


def section(path: str, label: str, text: str, refs: tuple[str, ...] = ()) -> Section:
    heading = f"RPO > {label.partition(' Abs.')[0]} Überschrift > Abs."
    return Section(f"rpo-2026:{path}", path, label, heading, 1, 9, 9, text, text, refs)


SECTIONS = (
    section("§23.1", "§ 23 Abs. 1", "Ein Fehlversuch zählt.\n1. Erstens\n2. Zweitens", ("§28",)),
    section("§28.1~1", "§ 28 Abs. 1 (Teil 1)", "Text", ()),
    replace(section("§23.1", "§ 23 Abs. 1", "Alter Text"), section_id="rpo-2022:§23.1"),
)


def citation(path: str, label: str) -> Citation:
    return Citation(
        section_id=f"rpo-2026:{path}",
        label=label,
        document_title=RPO.title,
        document_short_title=RPO.short_title,
        version_label=RPO.version_label,
        valid_from=RPO.valid_from,
    )


HITS = (
    RetrievalHit(
        SearchHit("rpo-2026:§23.1", 1, 0.032522, 2, 0.0811, 1, 0.8741),
        "§ 23 Abs. 1",
        "RPO",
        context_number=1,
    ),
    RetrievalHit(
        SearchHit("rpo-2026:§28.1~1", 2, 0.0161, None, None, 2, 0.8, direct=True),
        "§ 28 Abs. 1 (Teil 1)",
        "RPO",
    ),
)
ADVICE = Notice(
    NoticeType.HIGH_STAKES, "Hier geht es um viel. Lass dich beraten, bevor eine Frist abläuft."
)
ANSWERED = Answer(
    status=AnswerStatus.ANSWERED,
    retriever=Retriever.HYBRID,
    hits=HITS,
    timings=Timings(retrieval=120, llm=14800, total=14950),
    statements=(
        Statement("Du kannst sie zweimal wiederholen.", StatementKind.ANSWER, (0,)),
        Statement("Wenn du krank bist, zählt es nicht.", StatementKind.CONDITION, (0, 1)),
        Statement("Der Antrag ist unverzüglich zu stellen.", StatementKind.DEADLINE, (1,)),
        Statement("Der Prüfungsausschuss entscheidet.", StatementKind.RESPONSIBLE, (1,)),
        Statement("Drei Fehlversuche beenden das Studium.", StatementKind.CONSEQUENCE, (0,)),
        Statement("Jeder Fehlversuch zählt.", StatementKind.ANSWER, (0,)),
    ),
    citations=(citation("§23.1", "§ 23 Abs. 1"), citation("§28.1~1", "§ 28 Abs. 1 (Teil 1)")),
    terms=(
        TermNote(
            "Fehlversuch",
            "Ein Prüfungsversuch, der als nicht bestanden zählt.",
            "RPO, § 23 Abs. 1",
            source_section_id="rpo-2026:§23.1",
        ),
        TermNote(
            "unverzüglich",
            "Ohne schuldhaftes Zögern.",
            "§ 121 Abs. 1 BGB",
            source_url="https://www.gesetze-im-internet.de/bgb/__121.html",
        ),
    ),
    contacts=(CONTACT,),
    model="test-model",
    prompt_version="answer_v1",
)


def abstained(reason: AbstainReason) -> Answer:
    return Answer(
        status=AnswerStatus.ABSTAINED,
        retriever=Retriever.HYBRID,
        hits=HITS,
        timings=Timings(retrieval=80, total=81),
        abstain_reason=reason,
        nearest_sections=(citation("§23.1", "§ 23 Abs. 1"),),
        contacts=(CONTACT,),
    )


def failed(code: ErrorCode) -> Answer:
    return Answer(
        status=AnswerStatus.ERROR,
        retriever=Retriever.HYBRID,
        hits=HITS,
        timings=Timings(retrieval=80, total=81),
        error_code=code,
    )


@dataclass
class StandInAsk:
    answer: Answer | Exception
    calls: list[dict[str, Any]] = field(default_factory=list)

    def ask(
        self, question: str, *, topic: str | None = None, request_id: str | None = None
    ) -> Answer:
        self.calls.append({"question": question, "topic": topic, "request_id": request_id})
        checked_question(question, 8, 500)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@dataclass
class StandInSearch:
    hits: tuple[SearchHit, ...]
    calls: list[tuple[str, Retriever]] = field(default_factory=list)

    def search(self, question: str, retriever: Retriever = Retriever.HYBRID) -> list[SearchHit]:
        self.calls.append((question, retriever))
        return list(self.hits)


class StandInDocuments:
    def list_documents(self, *, include_inactive: bool) -> list[StoredDocument]:
        stored = [StoredDocument(RPO, True, 2), StoredDocument(OLD_RPO, False, 1)]
        return [document for document in stored if document.is_active or include_inactive]

    def sections_of(self, doc_key: str) -> list[Section]:
        return [found for found in SECTIONS if found.section_id.startswith(f"{doc_key}:")]

    def get_sections(self, section_ids: Sequence[str]) -> list[Section]:
        found = {section.section_id: section for section in SECTIONS}
        return [found[key] for key in section_ids if key in found]


class StandInCatalog:
    def topics(self) -> Sequence[Topic]:
        return TOPICS

    def terms(self) -> Sequence[Term]:
        return TERMS

    def examples(self) -> Sequence[str]:
        return EXAMPLES


@dataclass
class StandInReports:
    """Knows the answer to the request that every page of `Site` belongs to."""

    calls: list[tuple[str, ReportReason]] = field(default_factory=list)

    def add(self, request_id: str, reason: ReportReason) -> bool:
        self.calls.append((request_id, reason))
        return request_id == "c0ffee12"


class Site:
    """The application with stand-ins. Every page it returns has passed `read_page`."""

    def __init__(
        self,
        answer: Answer | Exception = ANSWERED,
        *,
        hits: tuple[SearchHit, ...] = tuple(item.hit for item in HITS),
        env: Environment = Environment.CI,
        **settings: Any,
    ) -> None:
        self.asked = StandInAsk(answer)
        self.searched = StandInSearch(hits)
        self.reported = StandInReports()
        services: Any = Services(
            settings=Settings(_env_file=None, env=env, **settings),
            ask=self.asked,
            search=self.searched,
            documents=StandInDocuments(),
            embeddings=None,
            embedder=None,
            catalog=StandInCatalog(),
            query_log=None,
            reports=self.reported,
        )
        self.app = create_app(services)
        install(self.app)
        self.client = TestClient(self.app, headers={"X-Request-ID": "c0ffee12"})

    def get(self, path: str, status: int = 200, **options: Any) -> Element:
        return self._page(self.client.get(path, **options), status)

    def ask(
        self, question: str = QUESTION, topic: str | None = None, status: int = 200, **options: Any
    ) -> Element:
        data = {"question": question} | ({"topic": topic} if topic is not None else {})
        return self._page(self.client.post("/ask", data=data, **options), status)

    def report(
        self, status: int = 200, headers: dict[str, str] | None = None, **data: str
    ) -> Element:
        return self._page(self.client.post("/reports", data=data, headers=headers), status)

    @staticmethod
    def _page(response: Any, status: int) -> Element:
        assert response.status_code == status, response.text
        assert response.headers["content-type"] == "text/html; charset=utf-8"
        assert response.headers["vary"] == "HX-Request"
        return read_page(response.text)
