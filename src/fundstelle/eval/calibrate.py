"""Search for the thresholds of the abstention (FR-EN-04, ADR-0008)."""

from collections.abc import Sequence
from dataclasses import dataclass

from fundstelle.domain.abstention import Signals, Thresholds, should_abstain

MIN_COS = tuple(step / 100 for step in range(70, 96))
MIN_LEX = (0.0, 0.01, 0.02, 0.05, 0.1)
MAX_WRONG_SHARE = 0.05


@dataclass(frozen=True)
class Observation:
    question_id: str
    answerable: bool
    signals: Signals


@dataclass(frozen=True)
class GridPoint:
    thresholds: Thresholds
    correct: int
    """Unanswerable questions the pair abstains from."""
    wrong: int
    """Answerable questions the pair abstains from."""


def search_grid(observations: Sequence[Observation]) -> list[GridPoint]:
    grid = []
    for thresholds in (Thresholds(cos, lex) for cos in MIN_COS for lex in MIN_LEX):
        abstained = [o for o in observations if should_abstain(o.signals, thresholds)]
        wrong = sum(o.answerable for o in abstained)
        grid.append(GridPoint(thresholds, len(abstained) - wrong, wrong))
    return grid


def recommend(
    grid: Sequence[GridPoint], answerable: int, max_wrong_share: float = MAX_WRONG_SHARE
) -> GridPoint:
    """Most correct abstentions among the pairs that reject few of the answerable questions.

    A pair always qualifies: with `min_lex` 0 nothing is rejected. A tie goes to the lower
    `min_cos`, then to the lower `min_lex`.
    """
    allowed = [point for point in grid if point.wrong <= max_wrong_share * answerable]
    return min(
        allowed,
        key=lambda point: (-point.correct, point.thresholds.min_cos, point.thresholds.min_lex),
    )


def format_calibration(observations: Sequence[Observation]) -> str:
    grid = search_grid(observations)
    answerable = sum(o.answerable for o in observations)
    unanswerable = len(observations) - answerable
    best = recommend(grid, answerable)
    lines = [
        "**Signale je Frage**",
        "",
        "| Frage | beantwortbar | max_cos | lex_top | Paragraf genannt |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {o.question_id} | {_yes(o.answerable)} | {_number(o.signals.max_cos, 3)}"
        f" | {_number(o.signals.lex_top, 3)} | {_yes(o.signals.ref_hit)} |"
        for o in observations
    ]
    lines += [
        "",
        f"**Enthaltungen: richtig (von {unanswerable}) / falsch (von {answerable})**",
        "",
        "| min_cos | " + " | ".join(f"min_lex {_number(lex, 2)}" for lex in MIN_LEX) + " |",
        "|---" * (len(MIN_LEX) + 1) + "|",
    ]
    for cos in MIN_COS:
        cells = [f"{p.correct} / {p.wrong}" for p in grid if p.thresholds.min_cos == cos]
        lines.append(f"| {_number(cos, 2)} | " + " | ".join(cells) + " |")
    lines.append("")
    if best.correct == 0:
        lines.append(
            "Kein Paar enthält sich richtig, ohne zu viele beantwortbare Fragen abzuweisen."
            " Beide Schwellen bleiben auf 0."
        )
    else:
        lines += [
            f"Empfohlen: FUNDSTELLE_ABSTAIN_MIN_COS={best.thresholds.min_cos}"
            f" FUNDSTELLE_ABSTAIN_MIN_LEX={best.thresholds.min_lex}",
            f"Richtig enthalten: {best.correct} von {unanswerable},"
            f" falsch enthalten: {best.wrong} von {answerable}",
        ]
    if best.wrong:
        rejected = [
            o.question_id
            for o in observations
            if o.answerable and should_abstain(o.signals, best.thresholds)
        ]
        safe = recommend(grid, answerable, max_wrong_share=0)
        lines += [
            f"Falsch enthalten bei: {', '.join(rejected)}",
            f"Ohne falsche Enthaltung: {safe.thresholds.min_cos} und {safe.thresholds.min_lex},"
            f" richtig enthalten: {safe.correct} von {unanswerable}",
        ]
    return "\n".join(lines)


def _yes(value: bool) -> str:
    return "ja" if value else "nein"


def _number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")
