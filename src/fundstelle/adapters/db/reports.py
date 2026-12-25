"""Reports on answers in PostgreSQL (07, table answer_reports)."""

from datetime import timedelta

from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from fundstelle.adapters.db.models import AnswerReportRow, QueryLogRow
from fundstelle.domain.answer import AnswerStatus
from fundstelle.domain.reports import AnswerReport, ReportReason


class SqlReportRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, request_id: str, reason: ReportReason) -> bool:
        # A client may choose its request id, so the same one can occur twice.
        logged = (
            select(
                QueryLogRow.answer_status,
                QueryLogRow.top_section_ids,
                QueryLogRow.model,
                QueryLogRow.prompt_version,
            )
            .where(QueryLogRow.request_id == request_id)
            .order_by(QueryLogRow.id.desc())
            .limit(1)
        )
        with self._engine.begin() as connection:
            answer = connection.execute(logged).one_or_none()
            if answer is None:
                return False
            connection.execute(
                insert(AnswerReportRow)
                .values(
                    request_id=request_id,
                    reason=reason.value,
                    answer_status=answer.answer_status,
                    section_ids=answer.top_section_ids,
                    model=answer.model,
                    prompt_version=answer.prompt_version,
                )
                .on_conflict_do_nothing(
                    index_elements=[AnswerReportRow.request_id, AnswerReportRow.reason]
                )
            )
        return True

    def list_reports(self, *, include_closed: bool) -> list[AnswerReport]:
        statement = select(AnswerReportRow.__table__).order_by(AnswerReportRow.id)
        if not include_closed:
            statement = statement.where(AnswerReportRow.resolved_at.is_(None))
        with self._engine.connect() as connection:
            return [
                AnswerReport(
                    id=row.id,
                    created_at=row.created_at,
                    request_id=row.request_id,
                    reason=ReportReason(row.reason),
                    answer_status=AnswerStatus(row.answer_status),
                    section_ids=tuple(row.section_ids),
                    model=row.model,
                    prompt_version=row.prompt_version,
                    resolved_at=row.resolved_at,
                )
                for row in connection.execute(statement)
            ]

    def close(self, report_id: int) -> bool:
        statement = (
            update(AnswerReportRow)
            .where(AnswerReportRow.id == report_id)
            # Closing twice keeps the first time, from which the retention counts.
            .values(resolved_at=func.coalesce(AnswerReportRow.resolved_at, func.now()))
        )
        with self._engine.begin() as connection:
            return connection.execute(statement).rowcount == 1

    def prune(self, days: int) -> int:
        limit = func.now() - timedelta(days=days)
        with self._engine.begin() as connection:
            return connection.execute(
                delete(AnswerReportRow).where(AnswerReportRow.resolved_at < limit)
            ).rowcount
