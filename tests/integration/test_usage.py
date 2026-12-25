"""T-I-17: the daily quota on a real database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from sqlalchemy import Engine, select

from fundstelle.adapters.db.models import LlmUsageRow
from fundstelle.adapters.db.usage import SqlUsageCounter

DAY = date(2027, 3, 1)


def stored(engine: Engine) -> dict[tuple[date, str], int]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(LlmUsageRow.day, LlmUsageRow.provider, LlmUsageRow.requests)
        )
        return {(day, provider): requests for day, provider, requests in rows}


def test_parallel_calls_never_exceed_the_limit(engine: Engine) -> None:
    counter = SqlUsageCounter(engine)
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: counter.try_consume(DAY, "openai_compat", 10), range(20)))
    assert results.count(True) == 10
    assert stored(engine) == {(DAY, "openai_compat"): 10}


def test_days_and_providers_are_counted_apart(engine: Engine) -> None:
    counter = SqlUsageCounter(engine)
    next_day = date(2027, 3, 2)
    assert counter.try_consume(DAY, "openai_compat", 1)
    assert not counter.try_consume(DAY, "openai_compat", 1)
    assert counter.try_consume(next_day, "openai_compat", 1)
    assert counter.try_consume(DAY, "other", 1)
    assert set(stored(engine).values()) == {1}


def test_limit_zero_allows_nothing(engine: Engine) -> None:
    assert not SqlUsageCounter(engine).try_consume(DAY, "openai_compat", 0)
    assert stored(engine) == {}
