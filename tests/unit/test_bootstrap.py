"""Wiring of the database connection."""

from collections.abc import Iterator

import pytest
from sqlalchemy.exc import OperationalError

from fundstelle import bootstrap
from fundstelle.config import Settings

NOWHERE = "postgresql+psycopg://user:secret@127.0.0.1:1/none"


@pytest.fixture(autouse=True)
def fresh_engine() -> Iterator[None]:
    bootstrap._shared_engine.cache_clear()
    yield
    bootstrap._shared_engine.cache_clear()


def settings(url: str = NOWHERE) -> Settings:
    return Settings.model_validate({"database_url": url})


def test_all_adapters_share_one_pool() -> None:
    assert bootstrap._engine(settings()) is bootstrap._engine(settings())
    assert bootstrap._engine(settings()) is not bootstrap._engine(settings(NOWHERE + "2"))


def test_database_errors_never_quote_the_question() -> None:
    engine = bootstrap._engine(settings())
    assert engine.hide_parameters
    with pytest.raises(OperationalError) as caught:
        engine.connect()
    assert "secret" not in str(caught.value)
