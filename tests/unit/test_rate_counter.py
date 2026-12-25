"""T-U-71 and the limit while the database is down (T-I-18 has the rest)."""

import logging
from datetime import UTC, date, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError

from fundstelle.adapters.db.rate_counter import SqlRateCounter
from fundstelle.api.app import create_app
from fundstelle.api.rate_limit import MemoryRateCounter, pseudonym
from fundstelle.config import Settings
from tests.api.standins import QUESTION, FakeAsk, services

START = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
ADDRESS = "203.0.113.7"


class BrokenDatabase:
    """Refuses every connection and counts the attempts."""

    def __init__(self) -> None:
        self.attempts = 0
        self.engine: Engine = create_engine("postgresql+psycopg://", creator=self._connect)

    def _connect(self) -> psycopg.Connection:
        self.attempts += 1
        raise psycopg.OperationalError("connection refused")


@pytest.fixture
def database() -> BrokenDatabase:
    return BrokenDatabase()


def counter(database: BrokenDatabase, limit: int = 10) -> SqlRateCounter:
    return SqlRateCounter(database.engine, MemoryRateCounter().hit, limit)


def test_pseudonym_changes_with_day_and_secret() -> None:  # T-U-71
    day = date(2027, 1, 15)
    name = pseudonym(ADDRESS, day, b"secret")
    assert name == pseudonym(ADDRESS, day, b"secret")
    assert name != pseudonym(ADDRESS, date(2027, 1, 16), b"secret")
    assert name != pseudonym(ADDRESS, day, b"other")
    assert ADDRESS not in name


def test_memory_takes_over_for_the_rest_of_the_minute(
    database: BrokenDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    broken = counter(database)
    with caplog.at_level(logging.ERROR):
        assert [broken.hit("a", START) for _ in range(12)] == list(range(1, 13))
        assert broken.hit("b", START) == 1
    assert database.attempts == 1
    assert [record.message for record in caplog.records] == ["rate_counter_failed"]


def test_database_is_asked_again_in_the_next_minute(database: BrokenDatabase) -> None:
    broken = counter(database)
    for minute in range(3):
        assert broken.hit("a", START + timedelta(minutes=minute)) == 1
    assert database.attempts == 3


@pytest.mark.parametrize(
    ("ask", "status"),
    [(FakeAsk(), 200), (FakeAsk(OperationalError("", {}, Exception())), 503)],
    ids=["only the counter fails", "the whole database fails"],
)
def test_requests_stay_limited_without_the_database(
    database: BrokenDatabase, ask: FakeAsk, status: int
) -> None:
    settings = Settings(_env_file=None, env="local", llm_mode="fake")
    app = create_app(
        services(settings=settings, ask=ask), rate_counter=counter(database), now=lambda: START
    )
    client = TestClient(app)
    responses = [client.post("/api/v1/ask", json={"question": QUESTION}) for _ in range(12)]
    assert [response.status_code for response in responses] == [status] * 10 + [429] * 2
