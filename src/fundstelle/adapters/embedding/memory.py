"""Vector search over a few vectors in memory, for comparisons in the evaluation."""

from collections.abc import Mapping

from fundstelle.domain.models import RankedHit


class MemoryVectorSearch:
    def __init__(self, vectors: Mapping[str, list[float]]) -> None:
        self._vectors = vectors

    def search(self, vector: list[float], k: int) -> list[RankedHit]:
        scored = [
            (sum(a * b for a, b in zip(vector, stored, strict=True)), position, section_id)
            for position, (section_id, stored) in enumerate(self._vectors.items(), 1)
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [
            RankedHit(section_id, position, rank, score)
            for rank, (score, position, section_id) in enumerate(scored[:k], 1)
        ]
