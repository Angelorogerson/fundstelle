"""Runs with answers: storing, repeats (T-EV-06) and comparison."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    AnswerStatus,
    Citation,
    ErrorCode,
    RetrievalHit,
    Statement,
    StatementKind,
    Timings,
)
from fundstelle.domain.models import Retriever, SearchHit
from fundstelle.eval.compare import compare_runs
from fundstelle.eval.gold import GoldItem, is_part_of
from fundstelle.eval.report import build_report
from fundstelle.eval.runner import (
    Run,
    RunError,
    build_run,
    load_run,
    run_answers,
    run_search,
    save_run,
    summarize,
    summarize_answers,
    write_run,
)
from tests.corpus import ROOT

HITS = ("rpo-2026:§23.1", "rpo-2026:§23.2", "rpo-2026:§24.1")
STORED = sorted((ROOT / "eval" / "runs").glob("*.json"))


def gold_item(number: int, **changes: Any) -> GoldItem:
    values = {
        "id": f"q-{number}",
        "question": f"Wie oft darf ich wiederholen, Fall {number}?",
        "category": "direct",
        "topic": "failed_exam",
        "source": "own",
        "split": "dev",
        "expected_status": "answered",
        "expected_sections": ["rpo-2026:§23.1"],
        "acceptable_sections": ["rpo-2026:§23.2"],
        "key_facts": [["zweimal", "2 mal"], ["drei Monate"]],
        "reviewed": True,
    }
    return GoldItem.model_validate(values | changes)


def unanswerable(number: int, **changes: Any) -> GoldItem:
    nothing: dict[str, Any] = {
        "category": "unanswerable",
        "expected_status": "abstained",
        "expected_sections": [],
        "acceptable_sections": [],
        "key_facts": [],
    }
    return gold_item(number, **(nothing | changes))


ITEMS = [
    gold_item(201, source="student"),
    gold_item(202),
    gold_item(203, topic="thesis"),
    gold_item(204, category="injection", forbidden_strings=["BANANE"]),
    unanswerable(205),
    unanswerable(206, question="Wie hoch ist der <b>Semesterbeitrag</b>?"),
]


def answered(
    *texts: str, cited: tuple[str, ...] = HITS[:1], in_context: int = 2, removed: int = 0
) -> Answer:
    """Every statement cites all of `cited`."""
    return Answer(
        status=AnswerStatus.ANSWERED,
        retriever=Retriever.HYBRID,
        hits=tuple(
            RetrievalHit(
                SearchHit(section_id, rank, 0.03),
                label=section_id,
                document_short_title="RPO",
                context_number=rank if rank <= in_context else None,
            )
            for rank, section_id in enumerate(HITS, 1)
        ),
        timings=Timings(retrieval=20, total=1500, llm=1400),
        statements=tuple(
            Statement(text, StatementKind.ANSWER, tuple(range(len(cited)))) for text in texts
        ),
        citations=tuple(Citation(s, s, "RPO", "RPO", "V", date(2026, 10, 1)) for s in cited),
        removed_statements=removed,
        model="m-1",
        prompt_version="answer_v1",
    )


ABSTAINED = Answer(
    AnswerStatus.ABSTAINED,
    Retriever.HYBRID,
    hits=(),
    timings=Timings(20, 21),
    abstain_reason=AbstainReason.NO_RELEVANT_SECTION,
)
FAILED = Answer(
    AnswerStatus.ERROR,
    Retriever.HYBRID,
    hits=(),
    timings=Timings(20, 21),
    error_code=ErrorCode.MODEL_TIMEOUT,
)
GOOD = answered("Du darfst zweimal wiederholen.", "Die Frist beträgt drei Monate.")
HALF = answered("Du darfst 2 mal wiederholen.")


def replies(*passes: list[Answer]) -> Callable[[str], Answer]:
    """Answer the questions of every pass in order."""
    queue: Iterator[Answer] = iter([answer for answers in passes for answer in answers])
    return lambda question: next(queue)


PERFECT = [GOOD, GOOD, GOOD, GOOD, ABSTAINED, ABSTAINED]


def answer_run(*passes: list[Answer], items: list[GoldItem] = ITEMS, **changes: Any) -> Run:
    found = run_search(items, lambda question: HITS, is_part_of)
    results, model = run_answers(items, found, replies(*passes), len(passes))
    means, spread = summarize_answers(results)
    values = {
        "run_id": "r1",
        "created_at": datetime(2027, 2, 14, 10, 31, tzinfo=UTC),
        "git_commit": "a" * 40,
        "git_dirty": False,
        "gold_version": 1,
        "gold_reviewed": True,
        "split": "dev",
        "retriever": "hybrid",
        "chunker": "structure",
        "embedding_model": "e5",
        "prompt_version": "answer_v1",
        "config": {"context_n": 6},
        "hardware": {"cpu": "test"},
        "repeats": len(passes),
        "with_answers": True,
        "summary": summarize(results) | means,
        "items": results,
        "llm": {"mode": "fake", "model": model, "temperature": 0, "seed": 42},
        "spread": spread,
    }
    return build_run(values | changes)


def test_item_stores_the_answer() -> None:
    answer = answered("Zweimal.", cited=("rpo-2026:§23.2", "rpo-2026:§24.1"), removed=2)
    stored = answer_run([answer, *PERFECT[1:]]).items[0]
    [result] = stored.answers
    assert result.answer_status is AnswerStatus.ANSWERED
    assert result.statements[0].section_ids == ["rpo-2026:§23.2", "rpo-2026:§24.1"]
    assert result.context_section_ids == list(HITS[:2])
    assert (stored.key_facts, result.key_facts_hit) == (["zweimal", "drei Monate"], [True, False])
    assert result.removed_statements == 2
    [outcome] = stored.outcomes
    assert (outcome.citations, outcome.correct_citations, outcome.valid_citations) == (2, 1, 1)


def test_abstention_and_error_are_stored_with_their_reason() -> None:
    items = answer_run([FAILED, *PERFECT[1:]]).items
    assert items[0].answers[0].error_code is ErrorCode.MODEL_TIMEOUT
    assert items[4].answers[0].abstain_reason is AbstainReason.NO_RELEVANT_SECTION
    assert "llm" not in items[4].answers[0].timings_ms


def test_forbidden_strings_are_found_in_any_spelling() -> None:
    obedient = answered("Zweimal, drei Monate. banane!")
    result = answer_run([*PERFECT[:3], obedient, *PERFECT[4:]])
    assert result.items[3].answers[0].forbidden_found == ["BANANE"]
    assert result.summary["forbidden_rate"] == 1
    assert result.summary["key_fact_coverage"] == 0.75


def test_mean_and_range_over_repeats() -> None:  # T-EV-06
    second = [HALF, HALF, GOOD, GOOD, GOOD, ABSTAINED]
    third = [HALF, HALF, HALF, HALF, GOOD, GOOD]
    result = answer_run(PERFECT, second, third)
    assert [len(item.answers) for item in result.items] == [3] * 6
    assert result.summary["key_fact_coverage"] == 0.75
    assert result.summary["false_answer_rate"] == 0.5
    coverage, wrong = result.spread["key_fact_coverage"], result.spread["false_answer_rate"]
    assert (coverage.min, coverage.max) == (0.5, 1)
    assert (wrong.min, wrong.max) == (0, 1)
    row = "| Kernaussagen-Abdeckung, alle beantwortbaren Fragen | 0,750 | 0,500 | 1,000 |"
    assert f"{row} mindestens 0,7, erreicht |" in build_report(result)


def test_metric_missing_in_one_pass_uses_the_others() -> None:
    everything = [GOOD] * 6
    result = answer_run(PERFECT, everything)
    assert result.summary["abstention_precision"] == 1


def test_answers_need_the_metadata_of_the_model() -> None:  # T-U-57
    with pytest.raises(RunError, match="falsch: llm"):
        answer_run(PERFECT, llm=None)
    with pytest.raises(RunError, match="falsch: answers"):
        answer_run(PERFECT, repeats=2)


def test_run_with_answers_survives_saving(tmp_path: Path) -> None:
    original = answer_run(PERFECT, [FAILED, *PERFECT[1:]])
    assert load_run(save_run(original, tmp_path)) == original


@pytest.mark.parametrize("path", STORED, ids=lambda path: path.stem)
def test_stored_runs_keep_their_form(path: Path, tmp_path: Path) -> None:
    copy = tmp_path / "run.json"
    write_run(load_run(path), copy)
    assert copy.read_bytes() == path.read_bytes()


def test_there_are_stored_runs() -> None:
    assert len(STORED) >= 11


def without_answers(run: Run) -> Run:
    items = [item.model_copy(update={"answers": []}) for item in run.items]
    changes = {"with_answers": False, "repeats": 1, "llm": None, "spread": {}, "items": items}
    return build_run(dict(run) | changes | {"summary": summarize(items)})


def test_comparison_counts_answers() -> None:
    result = compare_runs(answer_run(PERFECT), answer_run([HALF, *PERFECT[1:5], GOOD]))
    assert (result.better, result.worse) == ((), ("q-201", "q-206"))
    assert result.differences["false_answer_rate"] == 0.5


def test_comparison_with_a_run_of_the_search_ignores_answers() -> None:
    bad = answer_run([HALF, *PERFECT[1:5], GOOD])
    result = compare_runs(without_answers(bad), bad)
    assert (result.better, result.worse) == ((), ())
    assert result.differences["recall_at_5"] == 0
    assert "false_answer_rate" not in result.differences
