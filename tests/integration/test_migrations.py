"""T-I-01: all migrations run on an empty database, up and down."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

CONFIG = Config(Path(__file__).parents[2] / "alembic.ini")


def has_vector(url: str) -> bool:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            query = text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
            return connection.scalar(query) == 1
    finally:
        engine.dispose()


def test_upgrade_and_downgrade(test_database_url: str) -> None:
    command.upgrade(CONFIG, "head")
    assert has_vector(test_database_url)
    command.downgrade(CONFIG, "base")
    assert not has_vector(test_database_url)
    command.upgrade(CONFIG, "head")
    assert has_vector(test_database_url)
