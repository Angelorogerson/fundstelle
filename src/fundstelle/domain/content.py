"""Curated content: life situations, terms and contact points (FR-HI, ADR-0015).

Nothing here comes from the language model, and nothing here is evidence.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Topic:
    """A life situation such as a failed exam."""

    key: str
    title: str
    description: str = ""
    high_stakes: bool = False
    section_paths: tuple[str, ...] = ()
    """Paths without the year of the version, for example `rpo:§23`. A path covers its parts."""
    contact_keys: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class Contact:
    """A contact point: a function, never a person."""

    key: str
    role: str
    unit: str
    url: str
    checked_at: date
    default: bool = False


@dataclass(frozen=True)
class Term:
    """An explained term. The source is a section of the corpus or an external norm."""

    term: str
    variants: tuple[str, ...]
    explanation: str
    source_section_id: str | None = None
    source_label: str | None = None
    source_url: str | None = None
