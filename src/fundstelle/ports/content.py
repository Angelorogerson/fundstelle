"""Curated content catalogue."""

from collections.abc import Sequence
from typing import Protocol

from fundstelle.domain.content import Contact, Term, Topic


class ContentCatalog(Protocol):
    """Loaded and checked once at start. All lists keep the order of their files."""

    def topics(self) -> Sequence[Topic]: ...

    def high_stakes_triggers(self) -> Sequence[str]:
        """Normalised words in a question that call for advice (FR-HI-04)."""
        ...

    def terms(self) -> Sequence[Term]: ...

    def contacts(self) -> Sequence[Contact]: ...

    def examples(self) -> Sequence[str]:
        """Example questions without a life situation."""
        ...
