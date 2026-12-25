"""Requests per client and minute in PostgreSQL (07, table rate_counters; FA-28)."""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Connection, Engine, delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from fundstelle.adapters.db.models import RateCounterRow

_LOG = logging.getLogger(__name__)

# Only the current minute is ever read. The rest is for a second instance with a late clock.
_KEEP = timedelta(minutes=2)


class SqlRateCounter:
    """Counts in the database, so that a restart does not reset the limit.

    `memory` counts along and takes over for the rest of the minute if the database fails.
    So a request is never unlimited, and what still works, such as reading from a full
    database, is not refused. If nothing works, the route itself answers with 503.
    """

    def __init__(self, engine: Engine, memory: Callable[[str, datetime], int], limit: int) -> None:
        self._engine = engine
        self._memory = memory
        self._limit = limit
        self._cleaned: datetime | None = None
        self._failed: datetime | None = None

    def hit(self, client: str, window_start: datetime) -> int:
        counted = self._memory(client, window_start)
        # Above the limit the exact number is of no use, and a flood must not reach the database.
        if counted > self._limit or window_start == self._failed:
            return counted
        try:
            return self._count(client, window_start)
        except SQLAlchemyError:
            self._failed = window_start
            _LOG.exception("rate_counter_failed")
            return counted

    def _count(self, client: str, window_start: datetime) -> int:
        # One statement: the row lock lets parallel requests see each other's count.
        statement = (
            insert(RateCounterRow)
            .values(window_start=window_start, client_hash=client, requests=1)
            .on_conflict_do_update(
                index_elements=[RateCounterRow.window_start, RateCounterRow.client_hash],
                set_={"requests": RateCounterRow.requests + 1},
            )
            .returning(RateCounterRow.requests)
        )
        with self._engine.begin() as connection:
            requests = connection.execute(statement).scalar_one()
            # No job runs while the service sleeps, so the first request of a minute cleans up.
            if window_start != self._cleaned:
                _delete_before(connection, window_start - _KEEP)
                self._cleaned = window_start
        return requests


def prune_rate_counters(engine: Engine) -> int:
    """Delete finished windows, measured with the clock of the database."""
    with engine.begin() as connection:
        return _delete_before(connection, func.now() - _KEEP)


def _delete_before(connection: Connection, limit: datetime | ColumnElement[datetime]) -> int:
    return connection.execute(
        delete(RateCounterRow).where(RateCounterRow.window_start < limit)
    ).rowcount
