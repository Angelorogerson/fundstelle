"""T-U-30 to T-U-32: abstention before the language model (FR-EN-01)."""

import pytest

from fundstelle.domain.abstention import Signals, Thresholds, should_abstain, signals_of
from fundstelle.domain.models import SearchHit

LIMITS = Thresholds(min_cos=0.8, min_lex=0.05)


@pytest.mark.parametrize(
    ("ref_hit", "max_cos", "lex_top", "abstains"),
    [
        (True, 0.1, 0.0, False),
        (False, 0.8, 0.0, False),
        (False, 0.79, 0.05, False),
        (False, 0.79, 0.049, True),
    ],
)
def test_decision_table(ref_hit: bool, max_cos: float, lex_top: float, abstains: bool) -> None:
    assert should_abstain(Signals(max_cos, lex_top, ref_hit), LIMITS) is abstains


def test_thresholds_of_zero_never_abstain() -> None:
    assert not should_abstain(signals_of([]), Thresholds(0, 0))


def test_signals() -> None:
    hits = [
        SearchHit("a", 1, 0.03, lexical_rank=1, lexical_score=0.0, direct=True),
        SearchHit("b", 2, 0.03, lexical_rank=2, lexical_score=0.2, vector_rank=2, cosine=0.81),
        SearchHit("c", 3, 0.01, vector_rank=1, cosine=0.9),
    ]
    assert signals_of(hits) == Signals(max_cos=0.9, lex_top=0.2, ref_hit=True)
    assert signals_of(hits[2:]) == Signals(max_cos=0.9, lex_top=0.0, ref_hit=False)
