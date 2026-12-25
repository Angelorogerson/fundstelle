"""T-I-18: the rate limit lives in the database (FA-28)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, insert, select
from typer.testing import CliRunner

from fundstelle.adapters.db.models import RateCounterRow
from fundstelle.adapters.db.rate_counter import SqlRateCounter, prune_rate_counters
from fundstelle.api.app import create_app
from fundstelle.api.rate_limit import MemoryRateCounter, pseudonym
from fundstelle.cli import app
from fundstelle.config import Settings
from tests.api.standins import QUESTION, services

START = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)


def counter(engine: Engine, limit: int = 10) -> SqlRateCounter:
    """A new one knows as little as after a restart, or as a second instance."""
    return SqlRateCounter(engine, MemoryRateCounter().hit, limit)


def stored(engine: Engine) -> dict[tuple[datetime, str], int]:
    with engine.connect() as connection:
        rows = connection.execute(select(RateCounterRow.__table__))
        return {(row.window_start, row.client_hash): row.requests for row in rows}


def store(engine: Engine, *windows: datetime) -> None:
    rows = [{"window_start": start, "client_hash": "old", "requests": 1} for start in windows]
    with engine.begin() as connection:
        connection.execute(insert(RateCounterRow), rows)


def test_limit_survives_a_restart(engine: Engine) -> None:
    def start() -> TestClient:
        settings = Settings(_env_file=None, env="local", llm_mode="fake", rate_limit_secret="s")
        return TestClient(
            create_app(services(settings=settings), rate_counter=counter(engine), now=lambda: START)
        )

    def ask(client: TestClient) -> int:
        return client.post("/api/v1/ask", json={"question": QUESTION}).status_code

    first, restarted = start(), start()
    assert [ask(first) for _ in range(6)] == [200] * 6
    assert [ask(restarted) for _ in range(5)] == [200] * 4 + [429]
    # "testclient" stands in for the address and must not be stored.
    assert stored(engine) == {(START, pseudonym("testclient", START.date(), b"s")): 11}


def test_parallel_requests_never_exceed_the_limit(engine: Engine) -> None:
    instances = [counter(engine), counter(engine)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda n: instances[n % 2].hit("a", START), range(30)))
    assert sorted(result for result in results if result <= 10) == list(range(1, 11))


def test_clients_and_minutes_are_counted_apart(engine: Engine) -> None:
    limit = counter(engine)
    assert [limit.hit("a", START), limit.hit("a", START), limit.hit("b", START)] == [1, 2, 1]
    assert limit.hit("a", START + MINUTE) == 1


def test_first_request_of_a_minute_deletes_old_rows(engine: Engine) -> None:
    limit = counter(engine)
    store(engine, START - timedelta(hours=25), START - 3 * MINUTE, START - MINUTE)
    limit.hit("a", START)
    assert {start for start, _ in stored(engine)} == {START - MINUTE, START}

    store(engine, START - timedelta(hours=25))
    limit.hit("a", START)
    assert START - timedelta(hours=25) in {start for start, _ in stored(engine)}
    limit.hit("a", START + MINUTE)
    assert START - timedelta(hours=25) not in {start for start, _ in stored(engine)}


def test_prune_deletes_finished_windows(engine: Engine) -> None:
    now = datetime.now(UTC)
    store(engine, now - timedelta(hours=25), now)
    assert CliRunner().invoke(app, ["log", "prune"]).output == "0 Einträge gelöscht\n"
    assert set(stored(engine)) == {(now, "old")}
    assert prune_rate_counters(engine) == 0


def test_database_that_refuses_to_write(engine: Engine, test_database_url: str) -> None:
    """As a database without free space does: the memory keeps the limit."""
    read_only = create_engine(
        test_database_url, connect_args={"options": "-c default_transaction_read_only=on"}
    )
    limit = counter(read_only)
    assert [limit.hit("a", START) for _ in range(3)] == [1, 2, 3]
    read_only.dispose()
    assert stored(engine) == {}
