"""T-U-54: Cohen's kappa against values calculated by hand (EV-06)."""

import pytest

from fundstelle.eval.kappa import Agreement, agreement_of, is_reliable


@pytest.mark.parametrize(
    ("counts", "observed", "kappa"),
    [
        ((20, 15, 5, 10), 0.7, 0.4),  # example of the concept
        ((3, 7, 0, 0), 1.0, 1.0),
        ((1, 1, 1, 1), 0.5, 0.0),
        ((0, 0, 2, 2), 0.0, -1.0),
        ((45, 0, 0, 5), 0.9, 0.0),  # high agreement alone proves nothing
    ],
)
def test_kappa(counts: tuple[int, int, int, int], observed: float, kappa: float) -> None:
    agreement = Agreement(*counts)
    assert agreement.observed == pytest.approx(observed)
    assert agreement.kappa == pytest.approx(kappa)


def test_limit_is_reached_exactly() -> None:
    assert Agreement(4, 4, 1, 1).kappa == 0.6
    assert is_reliable(0.6)
    assert not is_reliable(0.5999)


def test_one_label_only_has_no_kappa() -> None:
    assert Agreement(12, 0, 0, 0).kappa is None
    assert not is_reliable(None)


def test_counting() -> None:
    pairs = [(True, True), (True, False), (False, True), (False, True), (False, False)]
    assert agreement_of(pairs) == Agreement(both_yes=1, both_no=1, only_first=1, only_second=2)
