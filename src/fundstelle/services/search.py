"""Search for sections (FR-SU)."""

from dataclasses import replace

from fundstelle.domain.fusion import FusionWeights, fuse
from fundstelle.domain.models import RankedHit, Retriever, SearchHit
from fundstelle.domain.references import question_references
from fundstelle.ports.embedding import Embedder
from fundstelle.ports.search import LexicalSearch, VectorSearch


class SearchService:
    def __init__(
        self,
        lexical: LexicalSearch,
        vector: VectorSearch,
        embedder: Embedder,
        *,
        k_lexical: int,
        k_vector: int,
        weights: FusionWeights,
    ) -> None:
        self._lexical = lexical
        self._vector = vector
        self._embedder = embedder
        self._k_lexical = k_lexical
        self._k_vector = k_vector
        self._weights = weights

    def search(self, question: str, retriever: Retriever = Retriever.HYBRID) -> list[SearchHit]:
        """Return hits, best first. Sections named in the question precede all others."""
        named: set[str] = set()
        by_text: list[RankedHit] = []
        by_vector: list[RankedHit] = []
        if retriever is not Retriever.VECTOR:
            by_text, named = self._search_text(question)
        if retriever is not Retriever.LEXICAL:
            by_vector = self._vector.search(self._embedder.embed_query(question), self._k_vector)
        hits = fuse(by_text, by_vector, self._weights)
        hits.sort(key=lambda hit: hit.section_id not in named)
        return [
            replace(hit, rank=rank, direct=hit.section_id in named)
            for rank, hit in enumerate(hits, 1)
        ]

    def _search_text(self, question: str) -> tuple[list[RankedHit], set[str]]:
        found = {hit.section_id: hit for hit in self._lexical.search(question, self._k_lexical)}
        named = {
            hit.section_id: found.get(hit.section_id, hit)
            for path in question_references(question)
            for hit in self._lexical.sections_for_reference(path)
        }
        ordered = list((named | found).values())[: self._k_lexical]
        return [replace(hit, rank=rank) for rank, hit in enumerate(ordered, 1)], set(named)
