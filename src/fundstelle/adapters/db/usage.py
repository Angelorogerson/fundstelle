"""Daily quota of external language models in PostgreSQL (FR-AN-06)."""

from datetime import date

from sqlalchemy import Engine
from sqlalchemy.dialects.postgresql import insert

from fundstelle.adapters.db.models import LlmUsageRow


class SqlUsageCounter:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def try_consume(self, day: date, provider: str, limit: int) -> bool:
        if limit < 1:  # The first call of a day inserts and meets no condition.
            return False
        # One statement: the row lock lets parallel calls see each other's count.
        statement = (
            insert(LlmUsageRow)
            .values(day=day, provider=provider, requests=1)
            .on_conflict_do_update(
                index_elements=[LlmUsageRow.day, LlmUsageRow.provider],
                set_={"requests": LlmUsageRow.requests + 1},
                where=LlmUsageRow.requests < limit,
            )
            .returning(LlmUsageRow.requests)
        )
        with self._engine.begin() as connection:
            return connection.scalar(statement) is not None
