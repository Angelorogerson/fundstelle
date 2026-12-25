"""Lexical and vector search."""

from typing import Protocol

from fundstelle.domain.models import RankedHit


class LexicalSearch(Protocol):
    def search(self, query: str, k: int) -> list[RankedHit]: ...

    def sections_for_reference(self, path: str) -> list[RankedHit]:
        """All active sections below a path, in document order and without a score."""
        ...


class VectorSearch(Protocol):
    def search(self, vector: list[float], k: int) -> list[RankedHit]: ...
