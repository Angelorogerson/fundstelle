"""T-U-30 to T-U-33, T-U-39 to T-U-44, T-U-65, T-U-70, T-S-01: the way of a question."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from typer.testing import CliRunner

from fundstelle import bootstrap, cli
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.embedding.memory import MemoryVectorSearch
from fundstelle.adapters.llm.fake import FakeBehaviour, FakeLanguageModel
from fundstelle.config import ConfigurationError, load_settings
from fundstelle.domain.abstention import Thresholds
from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    AnswerStatus,
    ErrorCode,
    NoticeType,
    StatementKind,
)
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.errors import (
    InvalidQuestionError,
    ModelTimeoutError,
    ModelUnavailableError,
    NoRecordingError,
    QuotaExhaustedError,
    UnknownTopicError,
)
from fundstelle.domain.fusion import FusionWeights
from fundstelle.domain.models import (
    DocumentInfo,
    RankedHit,
    Retriever,
    SearchHit,
    Section,
    StoredDocument,
)
from fundstelle.domain.validation import parse_output
from fundstelle.ports.llm import LlmRequest, LlmResult
from fundstelle.ports.logging import QueryLogEntry
from fundstelle.services.ask import AskService
from fundstelle.services.search import SearchService
from tests.corpus import ROOT, rpo_sections

QUESTION = "Wie oft darf ich eine Prüfung wiederholen?"
TEMPLATE = (ROOT / "prompts" / "answer_v1.txt").read_text(encoding="utf-8")
DOCUMENT = DocumentInfo(
    doc_key="rpo-2026",
    doc_type="rpo",
    title="Rahmenprüfungsordnung der htw saar",
    short_title="RPO",
    version_label="Fassung vom 14.07.2026",
    valid_from=date(2026, 10, 1),
    source_sha256="0",
    applies_to="alle Studiengänge",
    transition_section_id="rpo-2026:§33",
)
PATHS = ("§23.1", "§23.2", "§26.1", "§24.1", "§22.1", "§15.1", "§15.2", "§33")


class Clock:
    """Stands still unless a stand-in lets time pass."""

    def __init__(self) -> None:
        self.time = 100.0

    def monotonic(self) -> float:
        return self.time


class Documents:
    def __init__(self, sections: Sequence[Section]) -> None:
        self.sections = {section.section_id: section for section in sections}

    def get_sections(self, section_ids: Sequence[str]) -> list[Section]:
        return [self.sections[key] for key in section_ids if key in self.sections]

    def list_documents(self, *, include_inactive: bool) -> list[StoredDocument]:
        return [StoredDocument(DOCUMENT, True, len(self.sections))]

    def sections_of(self, doc_key: str) -> list[Section]:
        return list(self.sections.values())


class Search:
    def __init__(self, clock: Clock, hits: Sequence[SearchHit]) -> None:
        self.clock = clock
        self.hits = list(hits)

    def search(self, question: str, retriever: Retriever = Retriever.HYBRID) -> list[SearchHit]:
        assert retriever is Retriever.HYBRID
        self.clock.time += 0.12
        return self.hits


class Model:
    """Plays the given outputs and failures one after the other; each takes 1.5 s."""

    def __init__(self, clock: Clock, *results: str | Exception) -> None:
        self.clock = clock
        self.results = list(results)
        self.requests: list[LlmRequest] = []

    def generate(self, request: LlmRequest) -> LlmResult:
        self.requests.append(request)
        self.clock.time += 1.5
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return LlmResult(result, "model-x", 1500)


class Catalog:
    def topics(self) -> Sequence[Topic]:
        return (
            Topic(
                "failed_exam",
                "Prüfung nicht bestanden",
                section_paths=("rpo:§23",),
                contact_keys=("exam_office",),
            ),
            Topic(
                "cheating",
                "Täuschung",
                high_stakes=True,
                section_paths=("rpo:§26",),
                examples=("Ich wurde mit einem Spickzettel erwischt.",),
            ),
        )

    def high_stakes_triggers(self) -> Sequence[str]:
        return ("letzter versuch",)

    def terms(self) -> Sequence[Term]:
        return (
            Term(
                "Fehlversuch", ("Fehlversuche",), "Zählt mit.", source_section_id="rpo-2026:§23.2"
            ),
            Term("Verloren", ("wiederholt",), "Quelle fehlt.", source_section_id="rpo-2026:§99"),
        )

    def contacts(self) -> Sequence[Contact]:
        checked = date(2027, 1, 15)
        return (
            Contact("exam_office", "Prüfungsamt", "Verwaltung", "https://example.org/a", checked),
            Contact("advice", "Beratung", "Zentrale", "https://example.org/b", checked, True),
        )

    def examples(self) -> Sequence[str]:
        return ()


class Log:
    def __init__(self) -> None:
        self.entries: list[QueryLogEntry] = []

    def record(self, entry: QueryLogEntry) -> None:
        self.entries.append(entry)


def hits_for(*paths: str, **changes: Any) -> list[SearchHit]:
    return [
        SearchHit(f"rpo-2026:{path}", rank, 0.03 / rank, vector_rank=rank, cosine=0.9, **changes)
        for rank, path in enumerate(paths, 1)
    ]


def output(*statements: tuple[str, list[int]], kind: str = "answer") -> str:
    items = [{"text": text, "kind": kind, "citations": numbers} for text, numbers in statements]
    return json.dumps({"status": "answered", "statements": items})


VALID = output(("Zweimal.", [1]))
DECLINED = json.dumps({"status": "not_in_sources", "statements": []})


class Setup:
    """The service with stand-ins; a real section stands behind every path."""

    def __init__(
        self,
        *results: str | Exception,
        model: Any = None,
        search: Any = None,
        hits: Sequence[SearchHit] | None = None,
        sections: Sequence[Section] | None = None,
        **options: Any,
    ) -> None:
        self.clock = Clock()
        self.model = model or Model(self.clock, *results)
        self.log = Log()
        values: dict[str, Any] = {
            "prompt_template": TEMPLATE,
            "prompt_version": "answer_v1",
            "llm_mode": "fake",
            "thresholds": Thresholds(0, 0),
            "context_sections": 6,
            "context_chars": 6000,
            "min_question_chars": 8,
            "max_question_chars": 500,
        }
        self.service = AskService(
            search or Search(self.clock, hits_for(*PATHS) if hits is None else hits),
            Documents(rpo_sections() if sections is None else sections),
            self.model,
            Catalog(),
            self.log,
            self.clock,
            **(values | options),
        )

    def ask(self, question: str = QUESTION, **options: Any) -> Answer:
        return self.service.ask(question, **options)


def assert_sound(answer: Answer) -> None:
    """What holds for every answer, whatever happened before (05, section 6)."""
    assert (answer.status is AnswerStatus.ANSWERED) == bool(answer.statements)
    assert (answer.status is AnswerStatus.ABSTAINED) == (answer.abstain_reason is not None)
    assert (answer.status is AnswerStatus.ERROR) == (answer.error_code is not None)
    if answer.status is not AnswerStatus.ABSTAINED:
        assert answer.nearest_sections == ()
    assert len(answer.nearest_sections) <= 3
    assert len(answer.hits) <= 10
    assert answer.retriever is Retriever.HYBRID
    used = set()
    for statement in answer.statements:
        assert statement.citation_indexes
        used |= set(statement.citation_indexes)
    assert used == set(range(len(answer.citations)))


def test_answered_with_evidence() -> None:
    setup = Setup(output(("Zweimal.", [2, 1]), ("Es gibt Fehlversuche.", [2])))
    answer = setup.ask(f"  {QUESTION} ")
    assert_sound(answer)
    assert answer.status is AnswerStatus.ANSWERED
    assert [(s.text, s.citation_indexes) for s in answer.statements] == [
        ("Zweimal.", (0, 1)),
        ("Es gibt Fehlversuche.", (0,)),
    ]
    assert [c.section_id for c in answer.citations] == ["rpo-2026:§23.2", "rpo-2026:§23.1"]
    citation = answer.citations[0]
    assert (citation.label, citation.document_short_title) == ("§ 23 Abs. 2", "RPO")
    assert citation.document_title == DOCUMENT.title
    assert (citation.version_label, citation.valid_from) == (
        DOCUMENT.version_label,
        DOCUMENT.valid_from,
    )
    assert (answer.model, answer.prompt_version) == ("model-x", "answer_v1")
    assert (answer.timings.retrieval, answer.timings.llm, answer.timings.total) == (120, 1500, 1620)


def test_a_recorded_answer_is_marked() -> None:
    class Recorded:
        def generate(self, request: LlmRequest) -> LlmResult:
            return LlmResult(VALID, "replay", 0, is_recording=True)

    assert Setup(model=Recorded()).ask().is_recording
    assert not Setup(VALID).ask().is_recording


def test_the_model_gets_the_context_and_nothing_else() -> None:
    setup = Setup(VALID, context_sections=2)
    answer = setup.ask(f"  {QUESTION} ")
    [request] = setup.model.requests
    assert request.question == QUESTION
    assert request.context_section_ids == ("rpo-2026:§23.1", "rpo-2026:§23.2")
    assert (request.temperature, request.seed, request.max_output_tokens) == (0, 42, 512)
    assert request.prompt.count("<quelle nr=") == 2
    assert '<quelle nr="2" stelle="RPO, § 23 Abs. 2">' in request.prompt
    assert f"<frage>{QUESTION}</frage>" in request.prompt
    assert [hit.context_number for hit in answer.hits] == [1, 2] + [None] * 6
    assert [hit.hit.rank for hit in answer.hits] == list(range(1, 9))


def test_context_numbers_follow_the_selection_not_the_rank() -> None:
    lengths = {s.path: s.char_count for s in rpo_sections()}
    paths = ("§23.1", "§26.1", "§23.2")
    setup = Setup(
        output(("Fehlversuche bleiben erhalten.", [2])),
        hits=hits_for(*paths),
        context_chars=lengths["§23.1"] + lengths["§23.2"],
    )
    answer = setup.ask()
    assert [hit.context_number for hit in answer.hits] == [1, None, 2]
    assert [c.section_id for c in answer.citations] == ["rpo-2026:§23.2"]


@pytest.mark.parametrize(
    ("cosine", "lexical", "direct", "reason"),
    [
        (0.79, 0.04, False, AbstainReason.NO_RELEVANT_SECTION),
        (0.80, 0.04, False, None),
        (0.79, 0.05, False, None),
        (0.79, 0.04, True, None),
    ],
)
def test_abstention_before_the_model(  # T-U-30, T-U-31
    cosine: float, lexical: float, direct: bool, reason: AbstainReason | None
) -> None:
    hit = SearchHit("rpo-2026:§23.1", 1, 0.03, 1, lexical, 1, cosine, direct)
    setup = Setup(VALID, hits=[hit], thresholds=Thresholds(0.8, 0.05))
    answer = setup.ask()
    assert_sound(answer)
    assert answer.abstain_reason is reason
    assert len(setup.model.requests) == (0 if reason else 1)
    if reason:
        assert (answer.model, answer.prompt_version, answer.timings.llm) == (None, None, None)


def test_nearest_sections() -> None:  # T-U-32
    answer = Setup(thresholds=Thresholds(1, 1)).ask()
    assert [c.label for c in answer.nearest_sections] == [
        "§ 23 Abs. 1",
        "§ 23 Abs. 2",
        "§ 26 Abs. 1",
    ]
    assert answer.citations == ()


@pytest.mark.parametrize("options", [{"hits": []}, {"sections": []}, {"context_chars": 10}])
def test_without_context_nothing_is_asked(options: dict[str, Any]) -> None:
    setup = Setup(**options)
    answer = setup.ask()
    assert_sound(answer)
    assert answer.abstain_reason is AbstainReason.NO_RELEVANT_SECTION
    assert setup.model.requests == []
    assert len(setup.log.entries) == 1


@pytest.mark.parametrize("question", ["1234567", " 1234567 ", "x" * 501, "Wie oft\x00 denn?"])
def test_invalid_question(question: str) -> None:  # T-U-33
    setup = Setup()
    with pytest.raises(InvalidQuestionError):
        setup.ask(question)
    assert setup.log.entries == []


@pytest.mark.parametrize("question", ["12345678", "x" * 500])
def test_shortest_and_longest_question(question: str) -> None:  # T-U-33
    assert Setup(VALID).ask(question).status is AnswerStatus.ANSWERED


def test_unknown_topic() -> None:
    setup = Setup()
    with pytest.raises(UnknownTopicError):
        setup.ask(topic="weather")
    assert setup.clock.time == 100


def test_model_declines() -> None:  # T-U-41
    answer = Setup(DECLINED).ask()
    assert_sound(answer)
    assert answer.abstain_reason is AbstainReason.MODEL_DECLINED
    assert answer.model == "model-x"
    assert len(answer.nearest_sections) == 3


def test_no_statement_with_evidence() -> None:  # T-U-39
    setup = Setup(output(("Beliebig oft.", []), ("Nie.", [7])))
    answer = setup.ask()
    assert_sound(answer)
    assert answer.abstain_reason is AbstainReason.INSUFFICIENT_CITATIONS
    assert answer.removed_statements == 2
    assert answer.model == "model-x"
    assert setup.log.entries[0].removed_statements == 2


def test_removed_and_truncated_statements_are_counted() -> None:  # T-U-38, T-U-42
    statements = [("Ja.", [1]), ("Nein.", [9]), *[("Ja.", [2])] * 5]
    answer = Setup(output(*statements)).ask()
    assert len(answer.statements) == 4
    assert (answer.removed_statements, answer.truncated_statements) == (1, 2)


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (ModelTimeoutError("x"), ErrorCode.MODEL_TIMEOUT),
        (ModelUnavailableError("x"), ErrorCode.MODEL_UNAVAILABLE),
        (QuotaExhaustedError("x"), ErrorCode.QUOTA_EXHAUSTED),
        (NoRecordingError("x"), ErrorCode.NO_RECORDING),
    ],
)
def test_failures_of_the_model(failure: Exception, code: ErrorCode) -> None:  # T-U-43
    setup = Setup(failure)
    answer = setup.ask()
    assert_sound(answer)
    assert answer.error_code is code
    assert len(answer.hits) == len(PATHS)
    assert answer.timings.llm == 1500
    assert len(setup.model.requests) == 1
    assert setup.log.entries[0].error_code == code.value


def test_second_attempt_after_invalid_output() -> None:  # T-U-44
    setup = Setup("Das ist kein JSON.", VALID)
    answer = setup.ask()
    assert answer.status is AnswerStatus.ANSWERED
    assert answer.timings.llm == 3000
    first, second = setup.model.requests
    assert second == replace(first, prompt=second.prompt)
    assert second.prompt.startswith(first.prompt)
    assert second.prompt.endswith("Deine letzte Antwort war kein gültiges JSON nach Schema.")


def test_twice_invalid_output() -> None:  # T-U-44
    setup = Setup("kein JSON", '{"status": "answered"}', VALID)
    answer = setup.ask()
    assert_sound(answer)
    assert answer.error_code is ErrorCode.INVALID_MODEL_OUTPUT
    assert (answer.timings.llm, answer.model) == (3000, "model-x")
    assert len(setup.model.requests) == 2


def test_failure_in_the_second_attempt() -> None:
    answer = Setup("kein JSON", ModelTimeoutError("x")).ask()
    assert_sound(answer)
    assert (answer.error_code, answer.timings.llm) == (ErrorCode.MODEL_TIMEOUT, 3000)


@pytest.mark.parametrize("path", ["rpo:§24", "rpo:§24.1"])
def test_blocked_sections(path: str) -> None:  # T-U-70
    setup = Setup(VALID, blocked_paths=(path,))
    answer = setup.ask()
    assert_sound(answer)
    assert answer.abstain_reason is AbstainReason.SECTION_BLOCKED
    assert setup.model.requests == []
    # The blocked section is the fourth hit, but its text has to be linked.
    assert [c.label for c in answer.nearest_sections] == [
        "§ 24 Abs. 1",
        "§ 23 Abs. 1",
        "§ 23 Abs. 2",
    ]


def test_blocked_sections_outside_the_context_do_not_matter() -> None:  # T-U-70
    paths = ("rpo:§15.2", "rpo:§2", "spo:§23")
    assert Setup(VALID, blocked_paths=paths).ask().status is AnswerStatus.ANSWERED


def test_hints_of_an_answer() -> None:
    text = "Es gilt eine Frist, und Fehlversuche bleiben erhalten."
    answer = Setup(output((text, [2]), kind="deadline")).ask()
    [statement] = answer.statements
    assert (statement.text, statement.kind) == (text, StatementKind.ANSWER)
    assert answer.downgraded_deadlines == 1  # T-U-63
    assert answer.topic is not None
    assert answer.topic.key == "failed_exam"  # T-U-64
    assert [c.key for c in answer.contacts] == ["exam_office"]
    [term] = answer.terms  # T-U-66
    assert (term.term, term.source_label) == ("Fehlversuch", "RPO § 23 Abs. 2")
    [notice] = answer.notices  # T-U-68
    assert notice.type is NoticeType.APPLIES_TO
    assert notice.text.endswith("Prüfe die Übergangsbestimmungen (§ 33).")
    assert notice.section_id == "rpo-2026:§33"


def test_given_topic_wins() -> None:  # T-U-64
    answer = Setup(VALID).ask(topic="cheating")
    assert answer.topic is not None
    assert answer.topic.key == "cheating"
    assert [n.type for n in answer.notices] == [NoticeType.HIGH_STAKES, NoticeType.APPLIES_TO]


def test_sections_of_the_topic_lead_the_context() -> None:  # FR-SU-08
    setup = Setup(VALID)
    setup.ask(topic="cheating")
    first = setup.model.requests[0].context_section_ids[:3]
    assert first
    assert all(section_id.startswith("rpo-2026:§26") for section_id in first)


def test_a_known_topic_is_enough_to_ask_the_model() -> None:  # FR-SU-08, FR-EN-01
    strict = Thresholds(2, 2)
    assert Setup(VALID, thresholds=strict).ask().status is AnswerStatus.ABSTAINED
    assert Setup(VALID, thresholds=strict).ask(topic="cheating").status is AnswerStatus.ANSWERED


def test_a_typed_example_gets_the_context_of_a_clicked_one() -> None:  # FR-SU-08
    clicked, typed = Setup(VALID), Setup(VALID)
    question = "Ich wurde mit einem Spickzettel erwischt."
    clicked.ask(question, topic="cheating")
    typed.ask("ich wurde mit  einem Spickzettel erwischt")
    first, second = clicked.model.requests[0], typed.model.requests[0]
    assert first.context_section_ids == second.context_section_ids


@pytest.mark.parametrize("result", [VALID, DECLINED, ModelTimeoutError("x")])
def test_advice_in_every_status(result: str | Exception) -> None:  # T-U-65
    answer = Setup(result).ask("Das war mein letzter  Versuch!")
    assert answer.notices[0].type is NoticeType.HIGH_STAKES
    assert answer.topic is not None
    assert answer.contacts[0].key == "exam_office"
    general = answer.contacts[-1].key == "advice"
    assert general is (answer.status is AnswerStatus.ABSTAINED)


def test_log_entry_without_the_question() -> None:
    setup = Setup(VALID)
    setup.ask(f" {QUESTION}", request_id="abc")
    [entry] = setup.log.entries
    normalized = "wie oft darf ich eine prüfung wiederholen"
    assert entry == QueryLogEntry(
        request_id="abc",
        question_sha256=hashlib.sha256(normalized.encode()).hexdigest(),
        question_chars=len(QUESTION),
        llm_mode="fake",
        answer_status="answered",
        abstain_reason=None,
        error_code=None,
        top_section_ids=tuple(f"rpo-2026:{path}" for path in PATHS[:5]),
        removed_statements=0,
        timings_ms={"retrieval": 120, "llm": 1500, "total": 1620},
        model="model-x",
        prompt_version="answer_v1",
    )


def test_request_id_is_generated() -> None:
    setup = Setup(VALID, DECLINED)
    setup.ask()
    setup.ask()
    first, second = (entry.request_id for entry in setup.log.entries)
    assert first
    assert first != second


NUMBERS = st.lists(st.integers(-1, 9), max_size=4)
OUTPUTS = st.text(max_size=30) | st.lists(st.tuples(st.text(max_size=10), NUMBERS), max_size=7).map(
    lambda statements: output(*statements)
)


@settings(max_examples=60, deadline=None)  # a slow machine is no failure
@given(OUTPUTS, OUTPUTS, st.integers(1, 6))
def test_no_statement_without_evidence_leaves_the_service(
    first: str, second: str, size: int
) -> None:
    """Whatever the model returns: every statement was given and cites the context."""
    setup = Setup(first, second, context_sections=size)
    answer = setup.ask()
    assert_sound(answer)
    context = set(setup.model.requests[-1].context_section_ids)
    assert {c.section_id for c in answer.citations} <= context
    given_output = parse_output(first) or parse_output(second)
    texts = [s.text for s in given_output.statements] if given_output else []
    assert all(statement.text in texts for statement in answer.statements)


class NoLexicalSearch:
    def search(self, query: str, k: int) -> list[RankedHit]:
        return []

    def sections_for_reference(self, path: str) -> list[RankedHit]:
        return []


@pytest.mark.parametrize(
    ("behaviour", "expected"),
    [
        (FakeBehaviour.VALID, AnswerStatus.ANSWERED),
        (FakeBehaviour.INVALID_ONCE, AnswerStatus.ANSWERED),
        (FakeBehaviour.UNKNOWN_CITATION, AnswerStatus.ANSWERED),
        (FakeBehaviour.NOT_IN_SOURCES, AbstainReason.MODEL_DECLINED),
        (FakeBehaviour.NO_CITATION, AbstainReason.INSUFFICIENT_CITATIONS),
        (FakeBehaviour.OBEYS_SOURCES, AbstainReason.INSUFFICIENT_CITATIONS),  # T-S-01
        (FakeBehaviour.INVALID_JSON, ErrorCode.INVALID_MODEL_OUTPUT),
        (FakeBehaviour.TIMEOUT, ErrorCode.MODEL_TIMEOUT),
        (FakeBehaviour.UNAVAILABLE, ErrorCode.MODEL_UNAVAILABLE),
    ],
)
def test_real_regulation_with_the_stand_in_model(behaviour: FakeBehaviour, expected: str) -> None:
    embedder = FakeEmbedder()
    vectors = {s.section_id: embedder.embed_passage(s.search_text) for s in rpo_sections()}
    search = SearchService(
        NoLexicalSearch(),
        MemoryVectorSearch(vectors),
        embedder,
        k_lexical=20,
        k_vector=20,
        weights=FusionWeights(),
    )
    setup = Setup(model=FakeLanguageModel(behaviour), search=search)
    answer = setup.ask("Kann ich eine Prüfung wiederholen, wenn ich krank war?")
    assert_sound(answer)
    assert expected in (answer.status, answer.abstain_reason, answer.error_code)
    texts = {s.section_id: s.text for s in rpo_sections()}
    for statement in answer.statements:
        [index] = statement.citation_indexes
        assert statement.text in texts[answer.citations[index].section_id]


def test_wiring(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(bootstrap, "build_catalog", lambda settings: Catalog())
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    configured = load_settings(None)
    assert isinstance(bootstrap.build_ask_service(configured), AskService)
    wrong = configured.model_copy(update={"prompt_version": "answer_v0"})
    with pytest.raises(ConfigurationError, match="prompts/answer_v0.txt gibt es nicht"):
        bootstrap.build_ask_service(wrong)


def test_list_of_blocked_sections() -> None:
    assert bootstrap._blocked_paths("") == ()
    assert bootstrap._blocked_paths("rpo:§23, rpo:§24a.2,") == ("rpo:§23", "rpo:§24a.2")
    for value in ("rpo:§23 rpo:§24", "rpo-2026:§23", "§23", "rpo:23"):
        with pytest.raises(ConfigurationError, match="FUNDSTELLE_BLOCKED_SECTIONS"):
            bootstrap._blocked_paths(value)


def run_command(
    monkeypatch: pytest.MonkeyPatch, result: str | Exception, *arguments: str
) -> tuple[int, str]:
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    monkeypatch.setattr(cli, "require_index", lambda settings: None)
    monkeypatch.setattr(cli, "build_ask_service", lambda settings: Setup(result).service)
    finished = CliRunner().invoke(cli.app, ["ask", *arguments])
    return finished.exit_code, finished.output


def test_command_shows_answer_and_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    result = output(("Innerhalb eines Monats.", [1]), ("Ohne Beleg.", []), kind="deadline")
    code, shown = run_command(monkeypatch, result, QUESTION, "--topic", "cheating")
    assert code == 0
    assert "- Frist: Innerhalb eines Monats. [1]" in shown
    assert "[1] RPO, § 26 Abs. 1 (Fassung vom 14.07.2026) | rpo-2026:§26.1" in shown
    assert "Ohne gültigen Beleg entfernte Aussagen: 1" in shown
    assert "Hier geht es um viel." in shown
    assert "Beratung, Zentrale, https://example.org/b, gepflegt am 15.01.2027" in shown
    assert "Suche 120 ms | Sprachmodell 1500 ms | Gesamt 1620 ms | Modell model-x" in shown


def test_command_shows_abstention_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    code, shown = run_command(monkeypatch, DECLINED, QUESTION)
    assert code == 0
    assert "beantworten die Frage nicht eindeutig" in shown
    assert "- RPO, § 23 Abs. 1" in shown
    code, shown = run_command(monkeypatch, ModelTimeoutError("x"), QUESTION)
    assert code == 1
    assert "nicht rechtzeitig geantwortet" in shown
    assert "- RPO, § 23 Abs. 1 | rpo-2026:§23.1" in shown
    code, shown = run_command(monkeypatch, VALID, "zu kurz")
    assert code == 1
    assert "zwischen 8 und 500" in shown


def test_command_prints_json(monkeypatch: pytest.MonkeyPatch) -> None:
    code, shown = run_command(monkeypatch, VALID, QUESTION, "--json")
    assert code == 0
    answer = json.loads(shown)
    assert answer["status"] == "answered"
    assert answer["statements"] == [{"text": "Zweimal.", "kind": "answer", "citation_indexes": [0]}]
    assert answer["citations"][0]["valid_from"] == "2026-10-01"
