"""Quality gate for the search (EV-07, EV-08)."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fundstelle.eval.runner import Run, RunError


class Baseline(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    split: str
    retriever: str
    embedding_model: str
    gold_version: int
    metrics: dict[str, float] = Field(min_length=1)
    tolerance: float = Field(ge=0)
    run_id: str
    updated_at: str


@dataclass(frozen=True)
class GateRow:
    metric: str
    baseline: float
    value: float
    ok: bool


def load_baseline(path: Path) -> Baseline:
    try:
        return Baseline.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise RunError(f"{path} ist kein gültiger Bezugswert") from error


def check_gate(run: Run, baseline: Baseline) -> list[GateRow]:
    """Compare a run with the baseline; a different basis is an error, not a pass."""
    for name in ("split", "retriever", "embedding_model", "gold_version"):
        expected, actual = getattr(baseline, name), getattr(run, name)
        if expected != actual:
            raise RunError(
                f"{name} ist {actual}, der Bezugswert gilt für {expected}."
                " Ein neuer Bezugswert ist nötig (EV-08)"
            )
    if run.chunker != "structure":
        raise RunError("Die Schranke gilt nur für die Zerlegung nach Paragraf und Absatz")
    return [
        GateRow(
            metric,
            value,
            run.summary[metric],
            round(value - run.summary[metric], 4) <= baseline.tolerance,
        )
        for metric, value in baseline.metrics.items()
    ]


def format_gate(rows: list[GateRow]) -> str:
    lines = ["| Metrik | Bezugswert | Neu | Differenz | Ergebnis |", "|---|---|---|---|---|"]
    for row in rows:
        result = "gehalten" if row.ok else "verletzt"
        lines.append(
            f"| {row.metric} | {row.baseline:.4f} | {row.value:.4f}"
            f" | {row.value - row.baseline:+.4f} | {result} |"
        )
    return "\n".join(lines)
