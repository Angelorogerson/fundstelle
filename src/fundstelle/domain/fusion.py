"""Reciprocal rank fusion (FR-SU-04).

Ranks are combined instead of scores, because full-text scores and cosines do not share a scale.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from fundstelle.domain.models import RankedHit, SearchHit


@dataclass(frozen=True)
class FusionWeights:
    k: int = 60
    lexical: float = 1.0
    vector: float = 1.0


def fuse(
    lexical: Sequence[RankedHit], vector: Sequence[RankedHit], weights: FusionWeights
) -> list[SearchHit]:
    """Merge both lists. Ties go to the better single rank, then document, then position."""
    by_text = {hit.section_id: hit for hit in lexical}
    by_vector = {hit.section_id: hit for hit in vector}
    scored = []
    for section_id in by_text.keys() | by_vector.keys():
        text_hit, vector_hit = by_text.get(section_id), by_vector.get(section_id)
        score = 0.0
        if text_hit:
            score += weights.lexical / (weights.k + text_hit.rank)
        if vector_hit:
            score += weights.vector / (weights.k + vector_hit.rank)
        hits = [hit for hit in (text_hit, vector_hit) if hit]
        order = (
            -score,
            min(hit.rank for hit in hits),
            section_id.partition(":")[0],
            hits[0].position,
        )
        scored.append((order, section_id, score, text_hit, vector_hit))
    scored.sort(key=lambda item: item[:2])
    return [
        SearchHit(
            section_id=section_id,
            rank=rank,
            score=score,
            lexical_rank=text_hit.rank if text_hit else None,
            lexical_score=text_hit.score if text_hit else None,
            vector_rank=vector_hit.rank if vector_hit else None,
            cosine=vector_hit.score if vector_hit else None,
        )
        for rank, (_, section_id, score, text_hit, vector_hit) in enumerate(scored, 1)
    ]
