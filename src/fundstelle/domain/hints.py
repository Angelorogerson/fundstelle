"""Hints for students (FR-HI).

Everything here arranges or adds to a checked answer. No function adds or removes a
statement, changes its text or evidence, or calculates a date. Curated content stays
separate from the statements (ADR-0015).
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from fundstelle.domain.answer import Notice, NoticeType, Statement, StatementKind, TermNote
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.models import DocumentInfo
from fundstelle.domain.questions import normalize_question

HIGH_STAKES = Notice(
    NoticeType.HIGH_STAKES, "Hier geht es um viel. Lass dich beraten, bevor eine Frist abläuft."
)

_NUMBER = r"(?:\d+\.?|ein(?:s|e[nmrs]?)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)"
_UNIT = (
    r"(?:(?:Werk|Arbeits|Kalender)?tag(?:e[ns]?|s)?|(?:Kalender)?wochen?|monat(?:e[ns]?|s)?"
    r"|(?:Fach|Studien)?semester[ns]?|(?:Kalender|Studien)?jahr(?:e[ns]?|s)?)"
)
_MONTH = r"(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)"
_TIME = re.compile(
    rf"\b{_NUMBER}\s+{_UNIT}\b"
    rf"|\b\d{{1,2}}\.\s*(?:\d{{1,2}}\.|{_MONTH}\b)"
    r"|\b(?:unverzüglich|spätestens\b|vor\s+Beginn\b|bis\s+zum\b|innerhalb\b)",
    re.IGNORECASE,
)


def statement_kind(value: object) -> StatementKind:
    """The kind the model gave, or `answer` if it is missing or unknown (FR-HI-01)."""
    try:
        return StatementKind(value)  # type: ignore[arg-type]
    except ValueError:
        return StatementKind.ANSWER


def check_deadlines(statements: Sequence[Statement]) -> tuple[tuple[Statement, ...], int]:
    """Turn deadlines without a time into plain answers and count them (FR-HI-02)."""
    checked = tuple(
        replace(statement, kind=StatementKind.ANSWER)
        if statement.kind is StatementKind.DEADLINE and not _TIME.search(statement.text)
        else statement
        for statement in statements
    )
    changed = sum(old.kind is not new.kind for old, new in zip(statements, checked, strict=True))
    return checked, changed


def covers(path: str, section_id: str) -> bool:
    """Tell whether a path without a year, such as `rpo:§23`, contains the section.

    It contains everything below it in every version of the document, but not `§23a`.
    """
    doc_type, _, wanted = path.partition(":")
    doc_key, _, actual = section_id.partition(":")
    return doc_key.rpartition("-")[0] == doc_type and (
        actual == wanted or actual.startswith((f"{wanted}.", f"{wanted}~"))
    )


def topic_of(section_ids: Sequence[str], topics: Sequence[Topic]) -> Topic | None:
    """The topic most of the sections belong to; None without a clear winner (FR-HI-03)."""
    counts = [
        sum(
            any(covers(path, section_id) for path in topic.section_paths)
            for section_id in section_ids
        )
        for topic in topics
    ]
    most = max(counts, default=0)
    if most == 0 or counts.count(most) > 1:
        return None
    return topics[counts.index(most)]


def is_high_stakes(question: str, topic: Topic | None, triggers: Collection[str]) -> bool:
    """Tell whether the question calls for advice (FR-HI-04)."""
    normalized = normalize_question(question)
    return (topic is not None and topic.high_stakes) or any(
        normalize_question(trigger) in normalized for trigger in triggers
    )


def contacts_for(
    topic: Topic | None, contacts: Sequence[Contact], *, abstained: bool
) -> tuple[Contact, ...]:
    """The contacts of the topic, plus the general one if they may not be enough (FR-HI-05)."""
    by_key = {contact.key: contact for contact in contacts}
    chosen = {key: by_key[key] for key in (topic.contact_keys if topic else ()) if key in by_key}
    if abstained or not chosen:
        chosen |= {contact.key: contact for contact in contacts if contact.default}
    return tuple(chosen.values())


@dataclass(frozen=True)
class TermMatch:
    """The first place where a term occurs in a list of texts."""

    term: Term
    text_index: int
    start: int
    end: int


def find_terms(texts: Sequence[str], terms: Sequence[Term]) -> tuple[TermMatch, ...]:
    """Find each term once, as a whole word, in the order of the texts (FR-HI-06)."""
    matches = []
    for term in terms:
        pattern = _whole_word(term)
        found = ((index, pattern.search(text)) for index, text in enumerate(texts))
        first = next(((index, match) for index, match in found if match), None)
        if first:
            matches.append(TermMatch(term, first[0], first[1].start(), first[1].end()))
    return tuple(sorted(matches, key=lambda match: (match.text_index, match.start)))


def term_note(term: Term, section_name: str | None) -> TermNote | None:
    """Explain a term with its source; None if the source is missing.

    `section_name` names the source if it is a section of the corpus.
    """
    label = section_name if term.source_section_id else term.source_label
    if label is None:
        return None
    return TermNote(
        term=term.term,
        explanation=term.explanation,
        source_label=label,
        source_section_id=term.source_section_id,
        source_url=term.source_url,
    )


def applies_to_notice(document: DocumentInfo, transition_label: str | None) -> Notice | None:
    """Say for whom a document applies, and where older rules are explained (FR-HI-07)."""
    sentences = []
    if document.applies_to:
        sentences.append(f"Gilt laut Ordnung für: {document.applies_to.rstrip('.')}.")
    if transition_label:
        sentences.append(
            f"Hast du früher begonnen? Prüfe die Übergangsbestimmungen ({transition_label})."
        )
    if not sentences:
        return None
    return Notice(
        NoticeType.APPLIES_TO,
        " ".join(sentences),
        document.transition_section_id if transition_label else None,
    )


def _whole_word(term: Term) -> re.Pattern[str]:
    # Words may be separated by a line break in the text of a section.
    forms = (r"\s+".join(map(re.escape, form.split())) for form in (term.term, *term.variants))
    return re.compile(rf"(?<!\w)(?:{'|'.join(filter(None, forms))})(?!\w)", re.IGNORECASE)
