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


def names_other_law(text: str, position: int) -> bool:
    """Tell whether the reference ending at `position` belongs to another law."""
    while detail := _DETAIL.match(text, position):
        position = detail.end()
    return _OTHER_LAW.match(text, position) is not None


def extract_references(text: str) -> tuple[str, ...]:
    """Return referenced paths such as `§12.3` in order, without duplicates."""
    found: dict[str, None] = {}
    for match in _REFERENCE.finditer(text):
        if names_other_law(text, match.end()):
            continue
        paragraph = match["paragraph"]
        found[f"§{match['number']}" + (f".{paragraph}" if paragraph else "")] = None
    return tuple(found)
