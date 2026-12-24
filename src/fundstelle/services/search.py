"""Search for sections (FR-SU)."""

from fundstelle.domain.models import SearchHit
from fundstelle.domain.references import question_references
from fundstelle.ports.search import LexicalSearch


class SearchService:
    def __init__(self, lexical: LexicalSearch, k: int) -> None:
        self._lexical = lexical
        self._k = k

    def search(self, question: str) -> list[SearchHit]:
        """Sections named in the question come first, then the full-text hits."""
        hits = self._lexical.search(question, self._k)
        scores = {hit.section_id: hit.score for hit in hits}
        named = {
            section_id: None
            for path in question_references(question)
            for section_id in self._lexical.sections_for_reference(path)
        }
        ordered = [*named, *(section_id for section_id in scores if section_id not in named)]
        return [
            SearchHit(section_id, rank, scores.get(section_id, 0.0), section_id in named)
            for rank, section_id in enumerate(ordered[: self._k], 1)
        ]
