"""T-U-59: search for the thresholds of the abstention (FR-EN-04), with made-up signals."""

from fundstelle.domain.abstention import Signals, Thresholds
from fundstelle.eval.calibrate import (
    MIN_COS,
    MIN_LEX,
    GridPoint,
    Observation,
    format_calibration,
    recommend,
    search_grid,
)


def observed(answerable: bool, max_cos: float, lex_top: float, ref: bool = False) -> Observation:
    return Observation("q-000", answerable, Signals(max_cos, lex_top, ref))


def point(cos: float, lex: float, correct: int, wrong: int = 0) -> GridPoint:
    return GridPoint(Thresholds(cos, lex), correct, wrong)


def test_grid_has_the_steps_of_the_rule() -> None:
    assert (MIN_COS[0], MIN_COS[1], MIN_COS[-1], len(MIN_COS)) == (0.7, 0.71, 0.95, 26)
    assert MIN_LEX == (0, 0.01, 0.02, 0.05, 0.1)
    assert len(search_grid([observed(True, 0.9, 0.0)])) == 26 * 5


def test_counts_of_a_pair() -> None:
    observations = [
        observed(False, 0.80, 0.01),
        observed(False, 0.80, 0.03),
        observed(True, 0.80, 0.01),
        observed(True, 0.80, 0.01, ref=True),
        observed(True, 0.90, 0.00),
    ]
    grid = {(p.thresholds.min_cos, p.thresholds.min_lex): p for p in search_grid(observations)}
    assert grid[0.85, 0.02] == point(0.85, 0.02, correct=1, wrong=1)
    assert grid[0.85, 0.05] == point(0.85, 0.05, correct=2, wrong=1)
    assert grid[0.80, 0.05] == point(0.80, 0.05, correct=0)
    assert grid[0.95, 0.0] == point(0.95, 0.0, correct=0)


def test_most_correct_abstentions_within_five_percent() -> None:
    """20 answerable questions: one wrong abstention is allowed, two are not."""
    answerable = [observed(True, 0.90, 0.0)] * 18 + [
        observed(True, 0.84, 0.0),
        observed(True, 0.86, 0.0),
    ]
    unanswerable = [observed(False, cos, 0.0) for cos in (0.79, 0.845, 0.865)]
    best = recommend(search_grid([*answerable, *unanswerable]), len(answerable))
    assert best == point(0.85, 0.01, correct=2, wrong=1)


def test_tie_goes_to_the_lower_thresholds() -> None:
    grid = [point(0.9, 0.01, 3), point(0.8, 0.05, 3), point(0.8, 0.02, 3), point(0.7, 0.1, 2)]
    assert recommend(grid, 10) == point(0.8, 0.02, 3)


def test_output_names_the_recommended_settings() -> None:
    observations = [observed(True, 0.9, 0.2), observed(False, 0.75, 0.0)]
    text = format_calibration(observations)
    assert "| q-000 | nein | 0,750 | 0,000 | nein |" in text
    assert "| 0,76 | 0 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 |" in text
    assert "FUNDSTELLE_ABSTAIN_MIN_COS=0.76 FUNDSTELLE_ABSTAIN_MIN_LEX=0.01" in text
    assert "Richtig enthalten: 1 von 1, falsch enthalten: 0 von 1" in text


def test_output_names_the_cost_of_the_recommendation() -> None:
    answerable = [observed(True, 0.9, 0.2)] * 39 + [observed(True, 0.75, 0.05)]
    unanswerable = [observed(False, 0.8, 0.05), observed(False, 0.7, 0.0)]
    text = format_calibration([*answerable, *unanswerable])
    assert "Richtig enthalten: 2 von 2, falsch enthalten: 1 von 40" in text
    assert "Falsch enthalten bei: q-000" in text
    assert "Ohne falsche Enthaltung: 0.71 und 0.01, richtig enthalten: 1 von 2" in text


def test_nothing_is_recommended_without_a_correct_abstention() -> None:
    text = format_calibration([observed(True, 0.75, 0.0), observed(False, 0.99, 0.2)])
    assert "Empfohlen" not in text
    assert "bleiben auf 0" in text
