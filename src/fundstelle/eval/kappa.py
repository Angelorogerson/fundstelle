"""Agreement of two raters (EV-06)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

MIN_KAPPA = 0.6


@dataclass(frozen=True)
class Agreement:
    both_yes: int
    both_no: int
    only_first: int
    only_second: int

    @property
    def size(self) -> int:
        return self.both_yes + self.both_no + self.only_first + self.only_second

    @property
    def observed(self) -> float:
        return (self.both_yes + self.both_no) / self.size

    @property
    def kappa(self) -> float | None:
        """Cohen's kappa; None if both raters always give the same one label.

        Counts instead of shares, so that a value exactly at the limit is not lost to rounding.
        """
        first_yes = self.both_yes + self.only_first
        second_yes = self.both_yes + self.only_second
        by_chance = first_yes * second_yes + (self.size - first_yes) * (self.size - second_yes)
        if by_chance == self.size**2:
            return None
        agreed = self.size * (self.both_yes + self.both_no)
        return (agreed - by_chance) / (self.size**2 - by_chance)


def agreement_of(pairs: Sequence[tuple[bool, bool]]) -> Agreement:
    counts = Counter(pairs)
    return Agreement(
        both_yes=counts[True, True],
        both_no=counts[False, False],
        only_first=counts[True, False],
        only_second=counts[False, True],
    )


def is_reliable(kappa: float | None) -> bool:
    """Without a value there is no evidence that the second rater distinguishes anything."""
    return kappa is not None and kappa >= MIN_KAPPA
