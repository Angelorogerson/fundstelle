"""Turn answers and sections into what the templates show (09).

Texts from the model, the regulations and the curated files stay plain strings here;
the templates escape them.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import quote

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
)
from fundstelle.domain.content import Term
from fundstelle.domain.models import SearchHit, Section, StoredDocument

HEADINGS = {
    AnswerStatus.ANSWERED: "Antwort",
    AnswerStatus.ABSTAINED: "Enthaltung",
    AnswerStatus.ERROR: "Fundstellen ohne Antwort",
}
KIND_WORDS = {
    StatementKind.CONDITION: "Bedingung:",
    StatementKind.DEADLINE: "Frist:",
    StatementKind.RESPONSIBLE: "Zuständig:",
    StatementKind.CONSEQUENCE: "Folge:",
}
ABSTAIN_TEXTS = {
    AbstainReason.NO_RELEVANT_SECTION: (
        "Zu dieser Frage habe ich in den Dokumenten keine passende Regel gefunden."
        " Das heißt nicht, dass es keine Regel gibt."
    ),
    AbstainReason.MODEL_DECLINED: ("Die gefundenen Stellen beantworten die Frage nicht eindeutig."),
    AbstainReason.SECTION_BLOCKED: (
        "Zu diesem Paragrafen wird gerade eine Antwort überprüft. Bitte lies den Originaltext."
    ),
    AbstainReason.INSUFFICIENT_CITATIONS: (
        "Ich konnte keine Antwort bilden, die sich vollständig belegen lässt."
    ),
}
_NO_ANSWER = "Die Antwort konnte gerade nicht erzeugt werden."
_NO_QUOTA = (
    "Freie Fragen sind pro Tag begrenzt, für heute ist das Kontingent aufgebraucht."
    " Die Beispielfragen funktionieren immer."
)
ERROR_TEXTS = {
    ErrorCode.MODEL_UNAVAILABLE: _NO_ANSWER,
    ErrorCode.MODEL_TIMEOUT: _NO_ANSWER,
    ErrorCode.INVALID_MODEL_OUTPUT: _NO_ANSWER,
    ErrorCode.QUOTA_EXHAUSTED: _NO_QUOTA,
    ErrorCode.NO_RECORDING: _NO_QUOTA,
}
_HITS_TO_READ = 5
_PATH = re.compile(r"§(?P<number>\w+)(?:\.(?P<paragraph>\w+))?(?:~(?P<part>\d+))?")


@dataclass(frozen=True)
class Explanation:
    """The curated explanation of a term. `id` connects it with its button."""

    id: str
    term: str
    text: str
    source_label: str
    source_section_id: str | None
    source_url: str | None


@dataclass(frozen=True)
class TextPart:
    text: str
    explanation: Explanation | None = None


@dataclass(frozen=True)
class MarkedText:
    """A text cut into parts; joined together they are the unchanged text."""

    parts: tuple[TextPart, ...]

    @property
    def explanations(self) -> tuple[Explanation, ...]:
        return tuple(part.explanation for part in self.parts if part.explanation)


class TermMarker:
    """Marks each term once, at its first occurrence over all calls (FR-HI-06)."""

    def __init__(self, terms: Iterable[tuple[Sequence[str], Explanation]]) -> None:
        self._open = [(_whole_words(words), explanation) for words, explanation in terms]

    def mark(self, text: str) -> MarkedText:
        found = [
            (match.start(), match.end(), index)
            for index, (pattern, _) in enumerate(self._open)
            if (match := pattern.search(text))
        ]
        parts: list[TextPart] = []
        used: set[int] = set()
        position = 0
        for start, end, index in sorted(found, key=lambda item: (item[0], -item[1])):
            if start < position:
                continue
            if start > position:
                parts.append(TextPart(text[position:start]))
            parts.append(TextPart(text[start:end], self._open[index][1]))
            used.add(index)
            position = end
        if position < len(text):
            parts.append(TextPart(text[position:]))
        self._open = [item for index, item in enumerate(self._open) if index not in used]
        return MarkedText(tuple(parts))


def _whole_words(words: Sequence[str]) -> re.Pattern[str]:
    longest_first = sorted(words, key=len, reverse=True)
    return re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, longest_first))})(?!\w)", re.IGNORECASE)


@dataclass(frozen=True)
class StatementView:
    text: MarkedText
    word: str | None
    is_short_answer: bool
    citations: tuple[tuple[int, Citation], ...]
    """Number as shown, counted from 1, and the evidence behind it."""


@dataclass(frozen=True)
class AnswerView:
    answer: Answer
    heading: str
    origin: str
    is_recording: bool
    message: str | None
    """Why there is no answer; None if there is one."""
    offers_examples: bool
    deadlines: tuple[StatementView, ...]
    statements: tuple[StatementView, ...]
    advice: tuple[Notice, ...]
    validity: tuple[Notice, ...]
    hits_to_read: tuple[RetrievalHit, ...]


def answer_view(answer: Answer, terms: Iterable[Term]) -> AnswerView:
    marker = TermMarker(_terms_of_answer(answer.terms, terms))
    # The box with the deadlines stands above the statements, so it is marked first.
    deadlines = [
        _statement_view(answer, statement, marker)
        for statement in answer.statements
        if statement.kind is StatementKind.DEADLINE
    ]
    statements = [
        _statement_view(answer, statement, marker, is_first=index == 0)
        for index, statement in enumerate(answer.statements)
    ]
    # `Answer` has no such field yet; an unmarked answer must never claim to be checked.
    is_recording = bool(getattr(answer, "is_recording", False))
    return AnswerView(
        answer=answer,
        heading=HEADINGS[answer.status],
        origin="Geprüfte Beispielantwort" if is_recording else "KI-Antwort",
        is_recording=is_recording,
        message=_message(answer),
        offers_examples=answer.error_code in {ErrorCode.QUOTA_EXHAUSTED, ErrorCode.NO_RECORDING},
        deadlines=tuple(deadlines),
        statements=tuple(statements),
        advice=tuple(n for n in answer.notices if n.type is NoticeType.HIGH_STAKES),
        validity=tuple(n for n in answer.notices if n.type is NoticeType.APPLIES_TO),
        hits_to_read=answer.hits[:_HITS_TO_READ],
    )


def _message(answer: Answer) -> str | None:
    if answer.status is AnswerStatus.ABSTAINED:
        return ABSTAIN_TEXTS[answer.abstain_reason or AbstainReason.NO_RELEVANT_SECTION]
    if answer.status is AnswerStatus.ERROR:
        return ERROR_TEXTS[answer.error_code or ErrorCode.MODEL_UNAVAILABLE]
    return None


def _statement_view(
    answer: Answer, statement: Statement, marker: TermMarker, *, is_first: bool = False
) -> StatementView:
    return StatementView(
        text=marker.mark(statement.text),
        word=KIND_WORDS.get(statement.kind),
        is_short_answer=is_first and statement.kind is StatementKind.ANSWER,
        citations=tuple(
            (index + 1, answer.citations[index]) for index in statement.citation_indexes
        ),
    )


def _terms_of_answer(
    notes: Iterable[TermNote], terms: Iterable[Term]
) -> Iterable[tuple[Sequence[str], Explanation]]:
    variants = {term.term: term.variants for term in terms}
    for number, note in enumerate(notes, 1):
        yield (
            (note.term, *variants.get(note.term, ())),
            Explanation(
                id=f"answer-term-{number}",
                term=note.term,
                text=note.explanation,
                source_label=note.source_label,
                source_section_id=note.source_section_id,
                source_url=note.source_url,
            ),
        )


@dataclass(frozen=True)
class Reference:
    label: str
    section_id: str | None
    """None if the section it names is not stored."""


@dataclass(frozen=True)
class SectionView:
    section: Section
    document: StoredDocument | None
    text: MarkedText
    references: tuple[Reference, ...]

    @property
    def pages(self) -> str:
        first, last = self.section.page_from, self.section.page_to
        return f"Seite {first}" if first == last else f"Seiten {first}–{last}"


def section_view(
    section: Section,
    document: StoredDocument | None,
    terms: Iterable[Term],
    related: Mapping[str, Section],
) -> SectionView:
    """`related` holds the stored sections among `related_ids`."""
    doc_key = doc_key_of(section.section_id)
    references = []
    for path in section.refs:
        candidates = (f"{doc_key}:{candidate}" for candidate in _first_parts(path))
        target = next((key for key in candidates if key in related), None)
        references.append(Reference(path_label(path), target))
    marker = TermMarker(_terms_of_section(terms, related))
    return SectionView(section, document, marker.mark(section.text), tuple(references))


def related_ids(section: Section, terms: Iterable[Term]) -> list[str]:
    """Sections the view may link to: references and the sources of terms."""
    doc_key = doc_key_of(section.section_id)
    ids = [f"{doc_key}:{candidate}" for path in section.refs for candidate in _first_parts(path)]
    ids += [term.source_section_id for term in terms if term.source_section_id]
    return list(dict.fromkeys(ids))


def _first_parts(path: str) -> tuple[str, ...]:
    """A reference may name a whole section or a divided paragraph; both begin at part one."""
    return path, f"{path}~1", f"{path}.1", f"{path}.1~1"


def _terms_of_section(
    terms: Iterable[Term], related: Mapping[str, Section]
) -> Iterable[tuple[Sequence[str], Explanation]]:
    for number, term in enumerate(terms, 1):
        source = related.get(term.source_section_id or "")
        short_title = source.heading_path.partition(" > ")[0] if source else ""
        yield (
            (term.term, *term.variants),
            Explanation(
                id=f"section-term-{number}",
                term=term.term,
                text=term.explanation,
                source_label=(
                    term.source_label
                    or (f"{short_title}, {source.label}" if source else None)
                    or path_label((term.source_section_id or "").partition(":")[2])
                ),
                source_section_id=term.source_section_id,
                source_url=term.source_url,
            ),
        )


def retrieval_hits(
    hits: Iterable[SearchHit],
    sections: Mapping[str, Section],
    documents: Iterable[StoredDocument],
) -> list[RetrievalHit]:
    short_titles = {document.info.doc_key: document.info.short_title for document in documents}
    return [
        RetrievalHit(
            hit=hit,
            label=sections[hit.section_id].label,
            document_short_title=short_titles.get(doc_key_of(hit.section_id), ""),
        )
        for hit in hits
        if hit.section_id in sections
    ]


def doc_key_of(section_id: str) -> str:
    return section_id.partition(":")[0]


def section_url(section_id: str) -> str:
    return f"/sections/{quote(section_id, safe=':')}"


def path_label(path: str) -> str:
    """`§12.3` becomes `§ 12 Abs. 3`; a path of another form stays as it is."""
    match = _PATH.fullmatch(path)
    if match is None:
        return path
    label = f"§ {match['number']}"
    if match["paragraph"]:
        label += f" Abs. {match['paragraph']}"
    if match["part"]:
        label += f" (Teil {match['part']})"
    return label
