"""Reports on answers."""

from typing import Protocol

from fundstelle.domain.reports import AnswerReport, ReportReason


class ReportRepository(Protocol):
    def add(self, request_id: str, reason: ReportReason) -> bool:
        """Report the answer to this request; False if the query log does not know it.

        The same report again changes nothing and is True as well.
        """
        ...

    def list_reports(self, *, include_closed: bool) -> list[AnswerReport]:
        """Oldest first."""
        ...

    def close(self, report_id: int) -> bool:
        """Mark a report as done; False if there is none with this id."""
        ...

    def prune(self, days: int) -> int:
        """Delete reports closed more than `days` ago and return their number."""
        ...
