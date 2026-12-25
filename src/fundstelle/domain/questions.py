"""Rules for the text of a question."""

import re

from fundstelle.domain.errors import InvalidQuestionError

_PUNCTUATION_AT_END = re.compile(r"[\s.?!…,;:]+$")


def normalize_question(question: str) -> str:
    """Lower case, single spaces, no punctuation at the end (FR-AN-07).

    Recordings and the hash in the query log use this form.
    """
    return _PUNCTUATION_AT_END.sub("", " ".join(question.lower().split()))


def checked_question(question: str, min_chars: int, max_chars: int) -> str:
    """Return the trimmed question or raise `InvalidQuestionError` (FR-EN-05)."""
    trimmed = question.strip()
    if not min_chars <= len(trimmed) <= max_chars:
        raise InvalidQuestionError(
            f"Die Frage muss zwischen {min_chars} und {max_chars} Zeichen lang sein."
        )
    return trimmed
