"""Sections of a chosen life situation precede other hits (FR-SU-08)."""

from collections.abc import Sequence
from dataclasses import replace

from fundstelle.domain.models import SearchHit


def prefer(hits: Sequence[SearchHit], curated: Sequence[str], limit: int) -> list[SearchHit]:
    """Move the best `limit` curated sections up, behind those named in the question.

    Their order is that of the search; sections the search did not find fill the remaining
    places in the given order.
    """
    known = {hit.section_id for hit in hits}
    wanted = set(curated)
    candidates = [hit for hit in hits if hit.section_id in wanted and not hit.direct]
    candidates += [SearchHit(name, 0, 0.0) for name in curated if name not in known]
    first = [replace(hit, curated=True) for hit in candidates[:limit]]
    moved = {hit.section_id for hit in first}
    ordered = [
        *(hit for hit in hits if hit.direct),
        *first,
        *(hit for hit in hits if not hit.direct and hit.section_id not in moved),
    ]
    return [replace(hit, rank=rank) for rank, hit in enumerate(ordered, 1)]
