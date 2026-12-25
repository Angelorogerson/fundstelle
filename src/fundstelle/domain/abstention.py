"""Decide when not to answer (FR-EN-01)."""

from collections.abc import Sequence
from dataclasses import dataclass

from fundstelle.domain.models import SearchHit


@dataclass(frozen=True)
class Signals:
    max_cos: float
    """Highest cosine similarity of the vector search, 0 without a vector hit."""
    lex_top: float
    """Score of the best full-text hit, 0 without one."""
    ref_hit: bool
    """The question names a section that exists."""


@dataclass(frozen=True)
class Thresholds:
    min_cos: float
    min_lex: float


def signals_of(hits: Sequence[SearchHit]) -> Signals:
    return Signals(
        max_cos=max((hit.cosine for hit in hits if hit.cosine is not None), default=0.0),
        lex_top=max((hit.lexical_score or 0.0 for hit in hits), default=0.0),
        ref_hit=any(hit.direct for hit in hits),
    )


def should_abstain(signals: Signals, thresholds: Thresholds) -> bool:
    """True if neither search is sure enough. Thresholds of 0 never abstain."""
    return not (
        signals.ref_hit
        or signals.max_cos >= thresholds.min_cos
        or signals.lex_top >= thresholds.min_lex
    )
