"""T-U-56 and T-U-57: runs, comparison and report (US-11, NFA-07)."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from fundstelle.eval.compare import compare_runs
from fundstelle.eval.gold import is_part_of
from fundstelle.eval.report import build_report
from fundstelle.eval.runner import (
    Run,
    RunError,
    build_run,
    git_state,
    load_run,
    run_search,
    save_run,
    summarize,
)
from tests.unit.test_gold import GOLD

ITEMS = [item for item in GOLD.items if item.id in {"q-001", "q-002", "q-076"}]


def values(*first_hits: str) -> dict[str, Any]:
    """Metadata and results of a run that finds the given sections for every question."""
    items = run_search(ITEMS, lambda question: first_hits, is_part_of)
    return {
        "run_id": "r1",
        "created_at": datetime(2026, 12, 24, tzinfo=UTC),
        "git_commit": "a" * 40,
        "git_dirty": False,
        "gold_version": 1,
        "gold_reviewed": False,
        "split": "dev",
        "retriever": "lexical",
        "chunker": "structure",
        "embedding_model": None,
        "prompt_version": None,
        "config": {"k_lexical": 20},
        "hardware": {"cpu": "test"},
        "repeats": 1,
        "with_answers": False,
        "summary": summarize(items),
        "items": items,
    }


def run(*first_hits: str, **changes: Any) -> Run:
    return build_run(values(*first_hits) | changes)


def test_unanswerable_questions_have_no_metrics() -> None:
    result = run("rpo-2026:§23.1", "rpo-2026:§1.1", "rpo-2026:§23.5")
    assert [item.recall_at_5 for item in result.items] == [1, 1, None]
    assert result.summary["mrr_at_10"] == pytest.approx((1 + 1 / 3) / 2, abs=0.0001)


def test_comparison() -> None:  # T-U-56
    result = compare_runs(run("rpo-2026:§23.1"), run("rpo-2026:§23.5"))
    assert (result.better, result.worse) == (("q-002",), ("q-001",))
    assert result.differences["recall_at_5"] == 0


@pytest.mark.parametrize("changes", [{"split": "test"}, {"gold_version": 2}, {"items": []}])
def test_different_basis_is_rejected(changes: dict[str, Any]) -> None:  # T-U-56
    with pytest.raises(RunError):
        compare_runs(run("a"), run("a", **changes))


@pytest.mark.parametrize("field", ["git_commit", "gold_version"])
def test_run_without_metadata_is_rejected(field: str) -> None:  # T-U-57
    incomplete = values("a")
    del incomplete[field]
    with pytest.raises(RunError, match=field):
        build_run(incomplete)


def test_git_state_names_the_commit() -> None:
    assert len(str(git_state()["git_commit"])) == 40


def test_run_survives_saving(tmp_path: Path) -> None:
    original = run("rpo-2026:§23.1")
    assert load_run(save_run(original, tmp_path / "runs")) == original


def test_report_shows_limits_and_misses() -> None:
    text = build_report(run("rpo-2026:§23.1", git_dirty=True))
    assert "Vorläufig" in text
    assert "Ungültig für Vergleiche" in text
    assert "- q-002: Kann ich eine bestandene Prüfung" in text
    assert "- q-001" not in text


def test_report_does_not_reveal_test_questions() -> None:
    assert "q-002" not in build_report(run("rpo-2026:§23.1", split="test"))
