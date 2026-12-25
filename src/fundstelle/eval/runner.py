"""Run the gold questions against the search and store the result (EV-04, NFA-07)."""

import os
import platform
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from statistics import fmean
from time import perf_counter

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fundstelle.domain.errors import FundstelleError
from fundstelle.eval.gold import Category, ExpectedStatus, GoldItem, Source
from fundstelle.eval.metrics import first_ranks, ndcg, percentile, recall_at, reciprocal_rank


class RunError(FundstelleError):
    """A run is incomplete or cannot be compared."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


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
        fields = ", ".join(sorted({str(item["loc"][0]) for item in error.errors()}))
        raise RunError(f"Lauf nicht gespeichert, Angaben fehlen oder sind falsch: {fields}") from (
            error
        )


def save_run(run: Run, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{run.run_id}.json"
    path.write_text(run.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
    return path


def load_run(path: Path) -> Run:
    try:
        return Run.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RunError(f"{path} ist kein gültiger Lauf") from error
