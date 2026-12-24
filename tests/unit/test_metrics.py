"""T-U-47 to T-U-50: retrieval metrics (EV-04), with the examples of the concept."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fundstelle.eval.gold import is_part_of
from fundstelle.eval.metrics import first_ranks, ndcg, percentile, recall_at, reciprocal_rank


def test_recall() -> None:  # T-U-47
    assert recall_at(5, [2, 7]) == 0.5
    assert recall_at(5, [2, None]) == 0.5
    assert recall_at(3, [1, 4]) == 0.5


def test_reciprocal_rank() -> None:  # T-U-48
    assert reciprocal_rank([3, 8]) == pytest.approx(1 / 3)
    assert reciprocal_rank([None]) == 0
    assert reciprocal_rank([11]) == 0


def test_ndcg() -> None:  # T-U-49
    assert ndcg([1, 4]) == pytest.approx(0.8772, abs=0.00005)


def test_first_part_of_a_split_paragraph_counts() -> None:
    ranked = ["d:§8.30", "d:§8.3~2", "d:§8.3~1"]
    assert first_ranks(ranked, ["d:§8.3", "d:§9"], is_part_of) == [2, None]


@given(st.lists(st.none() | st.integers(1, 20), min_size=1, max_size=12))
def test_range(ranks: list[int | None]) -> None:  # T-U-50
    for value in (recall_at(5, ranks), reciprocal_rank(ranks), ndcg(ranks)):
        assert 0 <= value <= 1


def test_percentile() -> None:
    values = [float(n) for n in range(1, 21)]
    assert (percentile(values, 0.5), percentile(values, 0.95)) == (10, 19)
    assert percentile([7.0], 0.95) == 7
