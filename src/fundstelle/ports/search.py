"""Lexical and vector search."""

from typing import Protocol

from fundstelle.domain.models import SearchHit


class LexicalSearch(Protocol):
    def search(self, query: str, k: int) -> list[SearchHit]: ...

    def sections_for_reference(self, path: str) -> list[str]:
        """Ids of all active sections below a path, in document order."""
        ...
