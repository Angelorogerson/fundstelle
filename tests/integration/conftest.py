"""Integration tests need an empty PostgreSQL with pgvector.

They only use FUNDSTELLE_TEST_DATABASE_URL, never FUNDSTELLE_DATABASE_URL, because they
drop what they create. Without the variable they are skipped locally and fail in CI.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine

ALEMBIC = Config(Path(__file__).parents[2] / "alembic.ini")


@pytest.fixture
def test_database_url(monkeypatch: pytest.MonkeyPatch) -> str:
    url = os.environ.get("FUNDSTELLE_TEST_DATABASE_URL", "")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("FUNDSTELLE_TEST_DATABASE_URL is not set")
        pytest.skip("FUNDSTELLE_TEST_DATABASE_URL is not set")
    monkeypatch.setenv("FUNDSTELLE_DATABASE_URL", url)
    return url


@pytest.fixture
def engine(test_database_url: str) -> Iterator[Engine]:
    """A database with the current schema and no rows."""
    command.downgrade(ALEMBIC, "base")
    command.upgrade(ALEMBIC, "head")
    engine = create_engine(test_database_url)
    yield engine
    engine.dispose()
