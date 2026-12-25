"""Query log on PostgreSQL (07, table query_log)."""

import logging
from datetime import timedelta

from sqlalchemy import Engine, delete, func, insert
from sqlalchemy.exc import SQLAlchemyError

from fundstelle.adapters.db.models import QueryLogRow
from fundstelle.ports.logging import QueryLogEntry

_LOG = logging.getLogger(__name__)


class SqlQueryLog:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record(self, entry: QueryLogEntry) -> None:
        """Store the entry. A failure is logged only: nobody should lose an answer to it."""
        values = vars(entry) | {
            "top_section_ids": list(entry.top_section_ids),
            "timings_ms": dict(entry.timings_ms),
        }
        try:
            with self._engine.begin() as connection:
                connection.execute(insert(QueryLogRow).values(values))
        except SQLAlchemyError:
            _LOG.exception("query_log_failed")

    def prune(self, days: int) -> int:
        """Delete entries older than `days`, measured with the clock of the database."""
        limit = func.now() - timedelta(days=days)
        with self._engine.begin() as connection:
            return connection.execute(
                delete(QueryLogRow).where(QueryLogRow.created_at < limit)
            ).rowcount
