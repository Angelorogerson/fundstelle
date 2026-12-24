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
    old = {item.id: _quality(item) for item in before.items}
    new = {item.id: _quality(item) for item in after.items}
    if old.keys() != new.keys():
        raise RunError("Die Läufe enthalten verschiedene Fragen")
    return Comparison(
        differences={
            name: round(value - before.summary[name], 4) for name, value in after.summary.items()
        },
        better=tuple(key for key in old if new[key] > old[key]),
        worse=tuple(key for key in old if new[key] < old[key]),
    )


def _quality(item: ItemResult) -> tuple[float, float]:
    return (item.recall_at_5 or 0.0, item.ndcg_at_10 or 0.0)
