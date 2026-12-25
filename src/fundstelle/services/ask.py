"""Answer a question: search, abstain or ask the model, check, add hints (05, 06 section 5)."""

import hashlib
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from fundstelle.domain.abstention import Thresholds, should_abstain, signals_of
from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    AnswerStatus,
    Citation,
    ErrorCode,
    Notice,
    RetrievalHit,
    TermNote,
    Timings,
    TopicRef,
)
from fundstelle.domain.content import Topic
from fundstelle.domain.context import ContextItem, select_context
from fundstelle.domain.curated import prefer
from fundstelle.domain.errors import LanguageModelError, UnknownTopicError
from fundstelle.domain.hints import (
    HIGH_STAKES,
    applies_to_notice,
    check_deadlines,
    contacts_for,
    covers,
    find_terms,
    is_high_stakes,
    term_note,
    topic_of,
)
from fundstelle.domain.models import DocumentInfo, Retriever, SearchHit, Section
from fundstelle.domain.prompting import ANSWER_SCHEMA, Source, build_prompt, retry_prompt
from fundstelle.domain.questions import checked_question, normalize_question
from fundstelle.domain.validation import ModelOutput, check_citations, parse_output
from fundstelle.ports.clock import Clock
from fundstelle.ports.content import ContentCatalog
from fundstelle.ports.llm import LanguageModel, LlmRequest
from fundstelle.ports.logging import QueryLog, QueryLogEntry
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.services.search import SearchService

_SHOWN_HITS = 10
_TOPIC_SECTIONS = 3
_LOGGED_HITS = 5
_NEAREST = 3


@dataclass(frozen=True)
class _Found:
    """The hits of a search with the texts and documents behind them, best first."""

    hits: tuple[SearchHit, ...]
    sections: tuple[Section, ...]
    documents: Mapping[str, DocumentInfo]

    def document_of(self, section_id: str) -> DocumentInfo:
        return self.documents[_doc_key(section_id)]

    def citation(self, section: Section) -> Citation:
        document = self.document_of(section.section_id)
        return Citation(
            section_id=section.section_id,
            label=section.label,
            document_title=document.title,
            document_short_title=document.short_title,
            version_label=document.version_label,
            valid_from=document.valid_from,
        )

    def shown(self, context: Sequence[ContextItem] = ()) -> tuple[RetrievalHit, ...]:
        numbers = {item.section.section_id: item.number for item in context}
        return tuple(
            RetrievalHit(
                hit=hit,
                label=section.label,
                document_short_title=self.document_of(hit.section_id).short_title,
                context_number=numbers.get(hit.section_id),
            )
            for hit, section in zip(self.hits[:_SHOWN_HITS], self.sections, strict=False)
        )


@dataclass(frozen=True)
class _Generated:
    output: ModelOutput | None
    error: ErrorCode | None
    model: str | None
    is_recording: bool
    milliseconds: int


class AskService:
    def __init__(
        self,
        search: SearchService,
        documents: DocumentRepository,
        language_model: LanguageModel,
        catalog: ContentCatalog,
        query_log: QueryLog,
        clock: Clock,
        *,
        prompt_template: str,
        prompt_version: str,
        llm_mode: str,
        thresholds: Thresholds,
        context_sections: int,
        context_chars: int,
        min_question_chars: int,
        max_question_chars: int,
        blocked_paths: Sequence[str] = (),
    ) -> None:
        self._search = search
        self._documents = documents
        self._language_model = language_model
        self._catalog = catalog
        self._query_log = query_log
        self._clock = clock
        self._prompt_template = prompt_template
        self._prompt_version = prompt_version
        self._llm_mode = llm_mode
        self._thresholds = thresholds
        self._context_sections = context_sections
        self._context_chars = context_chars
        self._min_question_chars = min_question_chars
        self._max_question_chars = max_question_chars
        self._blocked_paths = tuple(blocked_paths)

    def ask(
        self, question: str, *, topic: str | None = None, request_id: str | None = None
    ) -> Answer:
        """Answer with evidence, abstain or report an error (05, section 6).

        `topic` is the key of the life situation the question was asked from. Raises
        `InvalidQuestionError` for a question that is too short or too long and
        `UnknownTopicError` for an unknown key. Failures of the language model are not
        raised; they come back as an answer with the status `error` and the hits.
        """
        question = checked_question(question, self._min_question_chars, self._max_question_chars)
        chosen = self._topic(topic) or self._topic_of_example(question)
        started = self._clock.monotonic()
        found = self._retrieve(question, chosen)
        retrieval = _milliseconds(self._clock.monotonic() - started)
        answer = self._answer(question, found, retrieval)
        answer = self._with_hints(answer, question, chosen, found)
        total = _milliseconds(self._clock.monotonic() - started)
        answer = replace(answer, timings=replace(answer.timings, total=total))
        self._record(answer, question, found, request_id or uuid.uuid4().hex)
        return answer

    def _topic(self, key: str | None) -> Topic | None:
        if key is None:
            return None
        for topic in self._catalog.topics():
            if topic.key == key:
                return topic
        raise UnknownTopicError("Diese Lebenslage gibt es nicht")

    def _topic_of_example(self, question: str) -> Topic | None:
        """An example gets the same context when it is clicked, typed or recorded."""
        asked = normalize_question(question)
        for topic in self._catalog.topics():
            if asked in map(normalize_question, topic.examples):
                return topic
        return None

    def _retrieve(self, question: str, topic: Topic | None) -> _Found:
        hits = self._search.search(question, Retriever.HYBRID)
        if topic and topic.section_paths:
            hits = prefer(hits, self._sections_of(topic), _TOPIC_SECTIONS)
        sections = {
            section.section_id: section
            for section in self._documents.get_sections([hit.section_id for hit in hits])
        }
        # A document replaced since the search leaves hits without a text.
        known = tuple(hit for hit in hits if hit.section_id in sections)
        return _Found(
            hits=known,
            sections=tuple(sections[hit.section_id] for hit in known),
            documents={
                document.info.doc_key: document.info
                for document in self._documents.list_documents(include_inactive=True)
            },
        )

    def _sections_of(self, topic: Topic) -> list[str]:
        """The curated sections of a life situation, in the order of the regulations."""
        return [
            section.section_id
            for document in self._documents.list_documents(include_inactive=False)
            for section in self._documents.sections_of(document.info.doc_key)
            if any(covers(path, section.section_id) for path in topic.section_paths)
        ]

    def _answer(self, question: str, found: _Found, retrieval_ms: int) -> Answer:
        """Abstain or ask the model. Hints and the total time follow in `ask`."""
        abstained = Answer(
            status=AnswerStatus.ABSTAINED,
            retriever=Retriever.HYBRID,
            hits=found.shown(),
            timings=Timings(retrieval=retrieval_ms, total=0),
            abstain_reason=AbstainReason.NO_RELEVANT_SECTION,
            nearest_sections=tuple(map(found.citation, found.sections[:_NEAREST])),
        )
        if not any(hit.curated for hit in found.hits) and should_abstain(
            signals_of(found.hits), self._thresholds
        ):
            return abstained
        # Only from the shown hits, so a reader can see everything the model was given.
        context = select_context(
            found.sections[:_SHOWN_HITS], self._context_sections, self._context_chars
        )
        if not context:
            return abstained
        if blocked := [item.section for item in context if self._is_blocked(item.section)]:
            # The blocked sections come first, because the reader is sent to their text.
            others = [section for section in found.sections if section not in blocked]
            nearest = [*blocked, *others][:_NEAREST]
            return replace(
                abstained,
                abstain_reason=AbstainReason.SECTION_BLOCKED,
                nearest_sections=tuple(map(found.citation, nearest)),
            )
        return self._answer_from(context, question, found, abstained)

    def _answer_from(
        self, context: Sequence[ContextItem], question: str, found: _Found, abstained: Answer
    ) -> Answer:
        """Ask the model and let only checked statements pass (FR-BE)."""
        evidence = {item.number: found.citation(item.section) for item in context}
        generated = self._generate(question, context, evidence)
        abstained = replace(
            abstained,
            hits=found.shown(context),
            timings=replace(abstained.timings, llm=generated.milliseconds),
            model=generated.model,
            is_recording=generated.is_recording,
            prompt_version=self._prompt_version,
        )
        if generated.output is None:
            return replace(
                abstained,
                status=AnswerStatus.ERROR,
                abstain_reason=None,
                nearest_sections=(),
                error_code=generated.error,
            )
        if generated.output.declined:
            return replace(abstained, abstain_reason=AbstainReason.MODEL_DECLINED)
        checked = check_citations(generated.output.statements, evidence)
        counted = replace(
            abstained,
            removed_statements=checked.removed,
            truncated_statements=checked.truncated,
        )
        if not checked.statements:
            return replace(counted, abstain_reason=AbstainReason.INSUFFICIENT_CITATIONS)
        return replace(
            counted,
            status=AnswerStatus.ANSWERED,
            abstain_reason=None,
            nearest_sections=(),
            statements=checked.statements,
            citations=checked.citations,
        )

    def _is_blocked(self, section: Section) -> bool:
        return any(covers(path, section.section_id) for path in self._blocked_paths)

    def _generate(
        self, question: str, context: Sequence[ContextItem], evidence: Mapping[int, Citation]
    ) -> _Generated:
        """Call the model, and once more if its output is invalid (FR-AN-04, FR-AN-05)."""
        sources = [
            Source(
                number=item.number,
                place=f"{evidence[item.number].document_short_title}, {item.section.label}",
                text=item.section.text,
            )
            for item in context
        ]
        request = LlmRequest(
            prompt=build_prompt(self._prompt_template, question, sources),
            schema=ANSWER_SCHEMA,
            question=question,
            context_section_ids=tuple(item.section.section_id for item in context),
        )
        output: ModelOutput | None = None
        model: str | None = None
        is_recording = False
        error = ErrorCode.INVALID_MODEL_OUTPUT
        started = self._clock.monotonic()
        try:
            for attempt in (request, replace(request, prompt=retry_prompt(request.prompt))):
                result = self._language_model.generate(attempt)
                model, is_recording = result.model_name, result.is_recording
                output = parse_output(result.text)
                if output is not None:
                    break
        except LanguageModelError as failure:
            error = ErrorCode(failure.code)
        return _Generated(
            output=output,
            error=error if output is None else None,
            model=model,
            is_recording=is_recording,
            milliseconds=_milliseconds(self._clock.monotonic() - started),
        )

    def _with_hints(
        self, answer: Answer, question: str, chosen: Topic | None, found: _Found
    ) -> Answer:
        """Add what helps students, in every status (FR-HI). Evidence stays as it is."""
        statements, downgraded = check_deadlines(answer.statements)
        cited = [citation.section_id for citation in answer.citations]
        nearest = [hit.section_id for hit in found.hits[:_NEAREST]]
        topic = chosen or topic_of(cited or nearest, self._catalog.topics())
        notices = self._applies_to_notices(cited, found)
        if is_high_stakes(question, topic, self._catalog.high_stakes_triggers()):
            notices.insert(0, HIGH_STAKES)
        return replace(
            answer,
            statements=statements,
            downgraded_deadlines=downgraded,
            topic=TopicRef(topic.key, topic.title) if topic else None,
            notices=tuple(notices),
            contacts=contacts_for(
                topic,
                self._catalog.contacts(),
                abstained=answer.status is AnswerStatus.ABSTAINED,
            ),
            terms=self._term_notes([statement.text for statement in statements], found),
        )

    def _applies_to_notices(self, cited: Sequence[str], found: _Found) -> list[Notice]:
        documents = [found.documents[key] for key in dict.fromkeys(map(_doc_key, cited))]
        labels = self._labels([document.transition_section_id for document in documents])
        notices = (
            applies_to_notice(document, labels.get(document.transition_section_id or ""))
            for document in documents
        )
        return [notice for notice in notices if notice]

    def _term_notes(self, texts: Sequence[str], found: _Found) -> tuple[TermNote, ...]:
        terms = [match.term for match in find_terms(texts, self._catalog.terms())]
        labels = {
            section_id: f"{found.document_of(section_id).short_title} {label}"
            for section_id, label in self._labels([t.source_section_id for t in terms]).items()
        }
        notes = (term_note(term, labels.get(term.source_section_id or "")) for term in terms)
        return tuple(note for note in notes if note)

    def _labels(self, section_ids: Iterable[str | None]) -> dict[str, str]:
        """The labels of the sections that exist, by their id."""
        wanted = [section_id for section_id in dict.fromkeys(section_ids) if section_id]
        found = self._documents.get_sections(wanted) if wanted else []
        return {section.section_id: section.label for section in found}

    def _record(self, answer: Answer, question: str, found: _Found, request_id: str) -> None:
        timings = {"retrieval": answer.timings.retrieval, "total": answer.timings.total}
        if answer.timings.llm is not None:
            timings["llm"] = answer.timings.llm
        self._query_log.record(
            QueryLogEntry(
                request_id=request_id,
                question_sha256=hashlib.sha256(normalize_question(question).encode()).hexdigest(),
                question_chars=len(question),
                llm_mode=self._llm_mode,
                answer_status=answer.status.value,
                abstain_reason=answer.abstain_reason.value if answer.abstain_reason else None,
                error_code=answer.error_code.value if answer.error_code else None,
                top_section_ids=tuple(hit.section_id for hit in found.hits[:_LOGGED_HITS]),
                removed_statements=answer.removed_statements,
                timings_ms=timings,
                model=answer.model,
                prompt_version=answer.prompt_version,
            )
        )


def _doc_key(section_id: str) -> str:
    return section_id.partition(":")[0]


def _milliseconds(seconds: float) -> int:
    return round(seconds * 1000)
