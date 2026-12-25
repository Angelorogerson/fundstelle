"""Compute embeddings (US-09)."""

from fundstelle.ports.embedding import Embedder, EmbeddingRepository


class IndexService:
    def __init__(self, embedder: Embedder, repository: EmbeddingRepository) -> None:
        self._embedder = embedder
        self._repository = repository

    def index(self, *, rebuild: bool = False) -> int:
        """Embed all sections that have no embedding of this model; return their number."""
        model = self._embedder.model_name
        if rebuild:
            self._repository.delete(model)
        texts = self._repository.missing(model)
        self._repository.save(
            model, {key: self._embedder.embed_passage(text) for key, text in texts.items()}
        )
        return len(texts)
