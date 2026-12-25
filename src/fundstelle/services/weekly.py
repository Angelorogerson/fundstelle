"""Weekly overview of the operation (AP-7.14)."""

from datetime import timedelta

from fundstelle.domain.weekly import WeeklyOverview, summarize
from fundstelle.ports.clock import Clock
from fundstelle.ports.statistics import Statistics


class WeeklyService:
    def __init__(self, statistics: Statistics, clock: Clock, *, daily_limit: int) -> None:
        self._statistics = statistics
        self._clock = clock
        self._daily_limit = daily_limit

    def overview(self, weeks: int) -> WeeklyOverview:
        """The last full days up to yesterday, so that runs a week apart leave no gap."""
        today = self._clock.now().date()
        days = [today - timedelta(days=back) for back in range(7 * weeks, 0, -1)]
        return summarize(
            days,
            self._statistics.answers(days[0], days[-1]),
            self._statistics.model_calls(days[0], days[-1]),
            self._statistics.report_reasons(days[0], days[-1]),
            self._daily_limit,
        )
