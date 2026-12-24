"""Text embedding."""

from collections.abc import Mapping
from typing import Protocol


class Embedder(Protocol):
    """Turns text into normalised vectors. Questions and passages may be treated differently."""

    @property
    def model_name(self) -> str: ...

    def embed_query(self, text: str) -> list[float]: ...

    def embed_passage(self, text: str) -> list[float]: ...


class EmbeddingRepository(Protocol):
    def missing(self, model_name: str) -> dict[str, str]:
        """Search texts of all sections without an embedding of this model, by section id."""
        ...

    def save(self, model_name: str, vectors: Mapping[str, list[float]]) -> None: ...

    def delete(self, model_name: str) -> None: ...
