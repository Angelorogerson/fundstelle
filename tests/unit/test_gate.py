"""T-EV-01 and T-EV-02: the quality gate (EV-07)."""

from typing import Any

import pytest

from fundstelle.eval.gate import Baseline, check_gate, format_gate
from fundstelle.eval.runner import Run, RunError
from tests.unit.test_runs import run

BASELINE = Baseline(
    split="dev",
    retriever="hybrid",
    embedding_model="m",
    gold_version=1,
    metrics={"recall_at_5": 0.8, "mrr_at_10": 0.6},
    tolerance=0.02,
    run_id="r",
    updated_at="2026-12-24",
)


def measured(recall: float, mrr: float, **changes: Any) -> Run:
    basis = {"retriever": "hybrid", "embedding_model": "m"}
    summary = {"recall_at_5": recall, "mrr_at_10": mrr}
    return run("rpo-2026:§23.1", **(basis | {"summary": summary} | changes))


@pytest.mark.parametrize(
    ("recall", "mrr", "ok"),
    [
        (0.8, 0.6, [True, True]),
        (0.78, 0.58, [True, True]),
        (0.779, 0.9, [False, True]),
        (0.9, 0.579, [True, False]),
    ],
)
def test_tolerance(recall: float, mrr: float, ok: list[bool]) -> None:
    rows = check_gate(measured(recall, mrr), BASELINE)
    assert [row.ok for row in rows] == ok
    assert format_gate(rows).count("verletzt") == ok.count(False)


@pytest.mark.parametrize(
    "changes",
    [
        {"gold_version": 2},
        {"embedding_model": "other"},
        {"split": "test"},
        {"retriever": "vector"},
        {"chunker": "naive"},
    ],
)
def test_other_basis_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(RunError):
        check_gate(measured(0.9, 0.9, **changes), BASELINE)
