"""Numbers of the operation, for the operator only."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Protocol

from fundstelle.domain.weekly import LoggedAnswer


class Statistics(Protocol):
    """Both days are included and counted in UTC."""

    def answers(self, first: date, last: date) -> Sequence[LoggedAnswer]: ...

    def model_calls(self, first: date, last: date) -> Mapping[date, int]:
        """Calls of the external language model by day; days without a call may be missing."""
        ...

    def report_reasons(self, first: date, last: date) -> Sequence[str]:
        """One reason for each report on an answer."""
        ...
