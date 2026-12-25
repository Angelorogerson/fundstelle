"""Compare two runs question by question (US-11)."""

from dataclasses import dataclass

from fundstelle.eval.runner import ItemResult, Run, RunError


@dataclass(frozen=True)
class Comparison:
    differences: dict[str, float]
    better: tuple[str, ...]
    worse: tuple[str, ...]


def compare_runs(before: Run, after: Run) -> Comparison:
    if before.split != after.split:
        raise RunError(f"Verschiedene Teile: {before.split} und {after.split}")
    if before.gold_version != after.gold_version:
        raise RunError(f"Verschiedene Goldstände: {before.gold_version} und {after.gold_version}")
    answers = before.with_answers and after.with_answers
    old = {item.id: _quality(item, answers) for item in before.items}
    new = {item.id: _quality(item, answers) for item in after.items}
    if old.keys() != new.keys():
        raise RunError("Die Läufe enthalten verschiedene Fragen")
    return Comparison(
        differences={
            name: round(value - before.summary[name], 4)
            for name, value in after.summary.items()
            if name in before.summary
        },
        better=tuple(key for key in old if new[key] > old[key]),
        worse=tuple(key for key in old if new[key] < old[key]),
    )


def _quality(item: ItemResult, answers: bool) -> tuple[float, float, float]:
    """The answer counts first, but only if both runs have answers."""
    return (item.quality if answers else 0.0, item.recall_at_5 or 0.0, item.ndcg_at_10 or 0.0)
