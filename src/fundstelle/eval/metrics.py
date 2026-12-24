"""Retrieval metrics (EV-04).

All functions take, for every expected section, the rank of its first hit or None. Two
expected sections share a rank if one naive chunk contains both.
"""

import math
from collections.abc import Callable, Sequence

type Ranks = Sequence[int | None]


def first_ranks(
    ranked: Sequence[str], expected: Sequence[str], matches: Callable[[str, str], bool]
) -> list[int | None]:
    return [
        next((rank for rank, hit in enumerate(ranked, 1) if matches(hit, section)), None)
        for section in expected
    ]


def recall_at(k: int, ranks: Ranks) -> float:
    return sum(rank is not None and rank <= k for rank in ranks) / len(ranks)


def reciprocal_rank(ranks: Ranks, k: int = 10) -> float:
    return max((1 / rank for rank in ranks if rank is not None and rank <= k), default=0.0)


def ndcg(ranks: Ranks, k: int = 10) -> float:
    gain = sum(1 / math.log2(rank + 1) for rank in {r for r in ranks if r is not None and r <= k})
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(ranks), k) + 1))
    return gain / ideal


def percentile(values: Sequence[float], share: float) -> float:
    """Nearest-rank percentile."""
    return sorted(values)[max(math.ceil(share * len(values)), 1) - 1]
