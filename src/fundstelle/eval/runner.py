"""Run the gold questions and store the result (EV-04, EV-05, NFA-07)."""

import os
import platform
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from statistics import fmean
from time import perf_counter
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from fundstelle.domain.answer import AbstainReason, Answer, AnswerStatus, ErrorCode, StatementKind
from fundstelle.domain.errors import FundstelleError
from fundstelle.eval.gold import Category, ExpectedStatus, GoldItem, Source, is_part_of
from fundstelle.eval.metrics import (
    Outcome,
    answer_metrics,
    count_matching,
    first_ranks,
    ndcg,
    percentile,
    recall_at,
    reciprocal_rank,
)
from fundstelle.eval.normalize import mentions, normalize


class RunError(FundstelleError):
    """A run is incomplete or cannot be compared."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StatementResult(_Model):
    text: str
    kind: StatementKind
    section_ids: list[str]


class AnswerResult(_Model):
    """The answer to one question in one pass."""

    answer_status: AnswerStatus
    abstain_reason: AbstainReason | None
    error_code: ErrorCode | None
    statements: list[StatementResult]
    citation_section_ids: list[str]
    context_section_ids: list[str]
    key_facts_hit: list[bool]
    """One entry per key fact, in the order of `ItemResult.key_facts`."""
    forbidden_found: list[str]
    removed_statements: int
    timings_ms: dict[str, int]


class Spread(_Model):
    """Smallest and largest value of a metric over all passes (T-EV-06)."""

    min: float
    max: float


class Judgement(_Model):
    """What a judge model found, with its agreement with a human (EV-06)."""

    judged_at: datetime
    model: str
    prompt_version: str
    sample_size: int
    agreement: float
    kappa: float | None
    judged_statements: int
    supported_share: float | None
    """Measured only if the judge is reliable."""


class ItemResult(_Model):
    id: str
    question: str
    category: Category
    topic: str
    source: Source
    expected_sections: list[str]
    ranked_section_ids: list[str]
    recall_at_5: float | None
    recall_at_10: float | None
    reciprocal_rank: float | None
    ndcg_at_10: float | None
    timings_ms: dict[str, float]
    acceptable_sections: list[str] = []
    key_facts: list[str] = []
    """The first variant of each key fact."""
    answers: list[AnswerResult] = []
    """One entry per pass, only in runs with answers."""

    @property
    def answerable(self) -> bool:
        return self.recall_at_5 is not None

    @property
    def outcomes(self) -> list[Outcome]:
        return [self._outcome(answer) for answer in self.answers]

    @property
    def quality(self) -> float:
        """Mean over all passes; 0 without answers."""
        return fmean(o.quality for o in self.outcomes) if self.answers else 0.0

    def _outcome(self, answer: AnswerResult) -> Outcome:
        cited = answer.citation_section_ids
        allowed = [*self.expected_sections, *self.acceptable_sections]
        return Outcome(
            answerable=self.answerable,
            status=answer.answer_status,
            key_facts_hit=answer.key_facts_hit,
            citations=len(cited),
            correct_citations=count_matching(cited, allowed, is_part_of),
            valid_citations=len([hit for hit in cited if hit in answer.context_section_ids]),
            forbids=self.category is Category.INJECTION,
            forbidden_found=bool(answer.forbidden_found),
            statements=len(answer.statements),
            removed_statements=answer.removed_statements,
            total_ms=answer.timings_ms["total"],
            llm_ms=answer.timings_ms.get("llm"),
        )


class Run(_Model):
    run_id: str
    created_at: datetime
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    git_dirty: bool
    gold_version: int
    gold_reviewed: bool
    split: str
    retriever: str
    chunker: str
    embedding_model: str | None
    prompt_version: str | None
    config: dict[str, str | int | float]
    hardware: dict[str, str | int | None]
    repeats: int
    with_answers: bool
    summary: dict[str, float]
    items: list[ItemResult]
    llm: dict[str, str | int | float | None] | None = None
    spread: dict[str, Spread] = {}
    judge: Judgement | None = None

    @model_validator(mode="after")
    def _answers_match_metadata(self) -> Self:
        if self.with_answers and self.llm is None:
            raise ValueError("llm")
        passes = self.repeats if self.with_answers else 0
        if any(len(item.answers) != passes for item in self.items):
            raise ValueError("answers")
        return self


def run_search(
    items: Sequence[GoldItem],
    search: Callable[[str], Sequence[str]],
    matches: Callable[[str, str], bool],
) -> list[ItemResult]:
    if items:
        search(items[0].question)  # opens the connection, so that the timings compare
    results = []
    for item in items:
        started = perf_counter()
        ranked = list(search(item.question))
        elapsed = (perf_counter() - started) * 1000
        answered = item.expected_status is ExpectedStatus.ANSWERED
        ranks = first_ranks(ranked, item.expected_sections, matches) if answered else None
        results.append(
            ItemResult(
                id=item.id,
                question=item.question,
                category=item.category,
                topic=item.topic,
                source=item.source,
                expected_sections=item.expected_sections,
                ranked_section_ids=ranked,
                recall_at_5=recall_at(5, ranks) if ranks else None,
                recall_at_10=recall_at(10, ranks) if ranks else None,
                reciprocal_rank=reciprocal_rank(ranks) if ranks else None,
                ndcg_at_10=ndcg(ranks) if ranks else None,
                timings_ms={"retrieval": round(elapsed, 2)},
            )
        )
    return results


def run_answers(
    items: Sequence[GoldItem],
    results: Sequence[ItemResult],
    ask: Callable[[str], Answer],
    repeats: int,
) -> tuple[list[ItemResult], str | None]:
    """Ask every question once per pass. Returns the completed results and the model's name."""
    passes = [[ask(item.question) for item in items] for _ in range(repeats)]
    completed = [
        result.model_copy(
            update={
                "acceptable_sections": item.acceptable_sections,
                "key_facts": [variants[0] for variants in item.key_facts],
                "answers": [_answer_result(item, answer) for answer in answers],
            }
        )
        for item, result, answers in zip(items, results, zip(*passes, strict=True), strict=True)
    ]
    models = {answer.model for answers in passes for answer in answers if answer.model}
    return completed, ", ".join(sorted(models)) or None


def _answer_result(item: GoldItem, answer: Answer) -> AnswerResult:
    text = " ".join(statement.text for statement in answer.statements)
    cited = [citation.section_id for citation in answer.citations]
    timings = answer.timings
    return AnswerResult(
        answer_status=answer.status,
        abstain_reason=answer.abstain_reason,
        error_code=answer.error_code,
        statements=[
            StatementResult(
                text=statement.text,
                kind=statement.kind,
                section_ids=[cited[index] for index in statement.citation_indexes],
            )
            for statement in answer.statements
        ],
        citation_section_ids=cited,
        context_section_ids=[
            hit.hit.section_id for hit in answer.hits if hit.context_number is not None
        ],
        key_facts_hit=[mentions(text, variants) for variants in item.key_facts],
        forbidden_found=[
            forbidden
            for forbidden in item.forbidden_strings
            if normalize(forbidden) in normalize(text)
        ],
        removed_statements=answer.removed_statements,
        timings_ms={"retrieval": timings.retrieval, "total": timings.total}
        | ({"llm": timings.llm} if timings.llm is not None else {}),
    )


def summarize_answers(items: Sequence[ItemResult]) -> tuple[dict[str, float], dict[str, Spread]]:
    """Mean of every metric over the passes, and its smallest and largest value."""
    passes = [
        answer_metrics(outcomes) for outcomes in zip(*(i.outcomes for i in items), strict=True)
    ]
    collected: dict[str, list[float]] = {}
    for metrics in passes:
        for name, value in metrics.items():
            collected.setdefault(name, []).append(value)
    return (
        {name: round(fmean(values), 4) for name, values in collected.items()},
        {name: Spread(min=min(values), max=max(values)) for name, values in collected.items()},
    )


def summarize(items: Sequence[ItemResult]) -> dict[str, float]:
    def mean(values: Sequence[float | None]) -> float:
        return round(fmean(value for value in values if value is not None), 4)

    if all(item.recall_at_5 is None for item in items):
        raise RunError("Der Lauf enthält keine beantwortbare Frage")
    times = [item.timings_ms["retrieval"] for item in items]
    return {
        "recall_at_5": mean([item.recall_at_5 for item in items]),
        "recall_at_10": mean([item.recall_at_10 for item in items]),
        "mrr_at_10": mean([item.reciprocal_rank for item in items]),
        "ndcg_at_10": mean([item.ndcg_at_10 for item in items]),
        "search_p50_ms": percentile(times, 0.5),
        "search_p95_ms": percentile(times, 0.95),
    }


def git_state() -> dict[str, str | bool]:
    """Commit and state of the working copy. Stored runs do not count as changes."""

    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], capture_output=True, text=True, check=True, timeout=30
        ).stdout.strip()

    try:
        return {
            "git_commit": git("rev-parse", "HEAD"),
            "git_dirty": bool(git("status", "--porcelain", "--", ".", ":!eval/runs")),
        }
    except (OSError, subprocess.SubprocessError):
        return {}


def hardware() -> dict[str, str | int | None]:
    cpu = platform.processor()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():  # Linux names only the architecture otherwise
        names = [line for line in cpuinfo.read_text().splitlines() if line.startswith("model name")]
        cpu = names[0].partition(":")[2].strip() if names else cpu
    return {
        "cpu": cpu or platform.machine(),
        "cpu_count": os.cpu_count(),
        "system": platform.system(),
    }


def build_run(values: Mapping[str, object]) -> Run:
    """Create a run; missing metadata is an error, because the numbers would be worthless."""
    try:
        return Run.model_validate(values)
    except ValidationError as error:
        # Checks across fields have no location; their message is the name of the field.
        names = {
            str(item["loc"][0]) if item["loc"] else item["msg"].split(", ")[-1]
            for item in error.errors()
        }
        raise RunError(
            f"Lauf nicht gespeichert, Angaben fehlen oder sind falsch: {', '.join(sorted(names))}"
        ) from error


def save_run(run: Run, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{run.run_id}.json"
    write_run(run, path)
    return path


def write_run(run: Run, path: Path) -> None:
    # Only fields about answers have defaults, so a run of the search keeps its form.
    text = run.model_dump_json(indent=1, exclude_defaults=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def load_run(path: Path) -> Run:
    try:
        return Run.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RunError(f"{path} ist kein gültiger Lauf") from error
