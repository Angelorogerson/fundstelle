"""Recognise section references in legal text (FR-CH-09)."""

import re

_REFERENCE = re.compile(
    r"§§?\s*(?P<number>\d+[a-z]?)\b(?:\s+(?:Abs\.|Absatz)\s*(?P<paragraph>\d+))?"
)
_DETAIL = re.compile(
    r"(?:\s*,)?\s+(?:(?:Abs\.|Absatz|Satz|S\.|Nummer|Nr\.)\s*\d+|(?:und|bis)\s+\d+)|\s*,\s*\d+"
)
_OTHER_LAW = re.compile(
    r"\s+(?:[A-ZÄÖÜ]\w*[A-ZÄÖÜ]\w*\b|(?:des\s+)?(?:[A-ZÄÖÜ]\w+\s+)?\w*[Gg]esetz)"
)


_QUESTION_REFERENCE = re.compile(
    r"(?:§§?|\bParagra(?:f|ph))\s*(?P<number>\d+[a-z]?)\b"
    r"(?:\s*(?:Abs\.?|Absatz)\s*(?P<paragraph>\d+))?",
    re.IGNORECASE,
)


def _law_after(text: str, position: int) -> str | None:
    while detail := _DETAIL.match(text, position):
        position = detail.end()
    match = _OTHER_LAW.match(text, position)
    return match.group().strip() if match else None


def names_other_law(text: str, position: int) -> bool:
    """Tell whether the reference ending at `position` belongs to another law."""
    return _law_after(text, position) is not None


def question_references(question: str) -> tuple[str, ...]:
    """Return the paths a question names, such as `§15` or `§15.2` (FR-SU-02).

    Unlike in the regulation itself, "§ 23 RPO" means the regulation, not another law.
    """
    found: dict[str, None] = {}
    for match in _QUESTION_REFERENCE.finditer(question):
        law = _law_after(question, match.end())
        if law is None or law.endswith("PO"):
            paragraph = match["paragraph"]
            path = f"§{match['number'].lower()}" + (f".{paragraph}" if paragraph else "")
            found[path] = None
    return tuple(found)


def extract_references(text: str) -> tuple[str, ...]:
    """Return referenced paths such as `§12.3` in order, without duplicates."""
    found: dict[str, None] = {}
    for match in _REFERENCE.finditer(text):
        if names_other_law(text, match.end()):
            continue
        paragraph = match["paragraph"]
        found[f"§{match['number']}" + (f".{paragraph}" if paragraph else "")] = None
    return tuple(found)
