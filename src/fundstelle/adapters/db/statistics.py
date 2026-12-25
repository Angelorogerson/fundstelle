"""Reads what the weekly overview counts. It never selects the checksum of a question."""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import ColumnElement, Engine, and_, func, select
from sqlalchemy.orm import InstrumentedAttribute

from fundstelle.adapters.db.models import AnswerReportRow, LlmUsageRow, QueryLogRow
from fundstelle.domain.weekly import LoggedAnswer


class SqlStatistics:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def answers(self, first: date, last: date) -> list[LoggedAnswer]:
        statement = select(
            QueryLogRow.created_at,
            QueryLogRow.answer_status,
            QueryLogRow.abstain_reason,
            QueryLogRow.error_code,
            QueryLogRow.top_section_ids,
            QueryLogRow.removed_statements,
            QueryLogRow.timings_ms,
        ).where(_within(QueryLogRow.created_at, first, last))
        with self._engine.connect() as connection:
            return [
                LoggedAnswer(
                    # The connection returns times in the zone of its session.
                    day=created_at.astimezone(UTC).date(),
                    status=status,
                    abstain_reason=reason,
                    error_code=code,
                    top_section_ids=tuple(section_ids),
                    removed_statements=removed,
                    timings_ms=timings,
                )
                for created_at, status, reason, code, section_ids, removed, timings in (
                    connection.execute(statement)
                )
            ]

    def model_calls(self, first: date, last: date) -> dict[date, int]:
        statement = (
            select(LlmUsageRow.day, func.sum(LlmUsageRow.requests))
            .where(LlmUsageRow.day.between(first, last))
            .group_by(LlmUsageRow.day)
        )
        with self._engine.connect() as connection:
            return {day: calls for day, calls in connection.execute(statement)}

    def report_reasons(self, first: date, last: date) -> list[str]:
        statement = select(AnswerReportRow.reason).where(
            _within(AnswerReportRow.created_at, first, last)
        )
        with self._engine.connect() as connection:
            return list(connection.scalars(statement))


def _within(
    column: InstrumentedAttribute[datetime], first: date, last: date
) -> ColumnElement[bool]:
    return and_(column >= _midnight(first), column < _midnight(last + timedelta(days=1)))


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), UTC)
