"""Select the context for an answer (FR-SU-05)."""

from collections.abc import Sequence
from dataclasses import dataclass

from fundstelle.domain.models import Section


@dataclass(frozen=True)
class ContextItem:
    number: int
    """The only number an answer may cite for this section."""
    section: Section


def select_context(
    sections: Sequence[Section], max_sections: int, max_chars: int
) -> list[ContextItem]:
    """Take sections in the given order; one that does not fit is skipped, never cut."""
    chosen: list[ContextItem] = []
    used = 0
    for section in sections:
        if len(chosen) == max_sections:
            break
        if used + section.char_count <= max_chars:
            used += section.char_count
            chosen.append(ContextItem(len(chosen) + 1, section))
    return chosen
