"""Rules for the curated content (FR-HI-03 to FR-HI-06).

The first three functions check a file on its own and run whenever the content is loaded.
`check_content` needs the stored sections and today's date and belongs to `content check`.
"""

import re
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.questions import normalize_question

MAX_EXPLANATION_CHARS = 200
MAX_AGE = timedelta(days=180)
_ADDRESS_OR_NUMBER = re.compile(r"@|\d{4}")


@dataclass(frozen=True)
class ContentReport:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


def topic_problems(
    topics: Sequence[Topic], triggers: Iterable[str], contact_keys: Collection[str]
) -> list[str]:
    problems = [f"{key}: Schlüssel mehrfach vergeben" for key in _repeated(t.key for t in topics)]
    problems += [
        f"{topic.key}: unbekannte Anlaufstelle {key}"
        for topic in topics
        for key in topic.contact_keys
        if key not in contact_keys
    ]
    problems += [
        f"Auslösewort '{trigger}' muss klein und ohne Satzzeichen am Ende geschrieben sein"
        for trigger in triggers
        if trigger != normalize_question(trigger)
    ]
    return problems


def term_problems(terms: Sequence[Term]) -> list[str]:
    problems = [
        f"{variant}: Schreibweise mehrfach vergeben"
        for variant in _repeated(variant.casefold() for term in terms for variant in term.variants)
    ]
    problems += [f"{term}: Begriff mehrfach vergeben" for term in _repeated(t.term for t in terms)]
    problems += [
        f"{term.term}: Erklärung hat {len(term.explanation)} Zeichen,"
        f" erlaubt sind {MAX_EXPLANATION_CHARS}"
        for term in terms
        if len(term.explanation) > MAX_EXPLANATION_CHARS
    ]
    return problems


def contact_problems(contacts: Sequence[Contact]) -> list[str]:
    problems = [f"{key}: Schlüssel mehrfach vergeben" for key in _repeated(c.key for c in contacts)]
    problems += [
        f"{contact.key}: E-Mail-Adressen und Telefonnummern sind nicht erlaubt"
        for contact in contacts
        if _ADDRESS_OR_NUMBER.search(f"{contact.role} {contact.unit}")
    ]
    defaults = sum(contact.default for contact in contacts)
    if defaults != 1:
        problems.append(
            f"{defaults} allgemeine Anlaufstellen (default: true), nötig ist genau eine"
        )
    return problems


def check_content(
    topics: Sequence[Topic],
    terms: Sequence[Term],
    contacts: Sequence[Contact],
    section_ids: Collection[str] | None,
    today: date,
) -> ContentReport:
    """Compare the content with the known sections; `None` skips that part."""
    errors: list[str] = []
    if section_ids is not None:
        errors += [
            f"{topic.key}: Abschnittspfad {path} gibt es nicht"
            for topic in topics
            for path in topic.section_paths
            if not any(_covers(path, section_id) for section_id in section_ids)
        ]
        errors += [
            f"{term.term}: Abschnitt {term.source_section_id} gibt es nicht"
            for term in terms
            if term.source_section_id is not None and term.source_section_id not in section_ids
        ]
    warnings = [
        f"{contact.key}: zuletzt geprüft am {contact.checked_at:%d.%m.%Y},"
        f" das ist mehr als {MAX_AGE.days} Tage her"
        for contact in contacts
        if today - contact.checked_at > MAX_AGE
    ]
    # A mistyped year would otherwise silence the warning above for a long time.
    warnings += [
        f"{contact.key}: Prüfdatum {contact.checked_at:%d.%m.%Y} liegt in der Zukunft"
        for contact in contacts
        if contact.checked_at > today
    ]
    return ContentReport(tuple(errors), tuple(warnings))


def _covers(path: str, section_id: str) -> bool:
    """Tell whether `rpo:§23` covers a section such as `rpo-2026:§23.1~2`."""
    doc_type, _, wanted = path.partition(":")
    doc_key, _, found = section_id.partition(":")
    return doc_key.partition("-")[0] == doc_type and (
        found == wanted or found.startswith((f"{wanted}.", f"{wanted}~"))
    )


def _repeated(values: Iterable[str]) -> list[str]:
    return [value for value, count in Counter(values).items() if count > 1]
