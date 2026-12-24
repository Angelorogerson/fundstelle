"""Alembic environment. The database is chosen by FUNDSTELLE_DATABASE_URL only."""

from alembic import context
from sqlalchemy import create_engine, pool

from fundstelle.config import load_settings


def run_migrations() -> None:
    url = load_settings().database_url.get_secret_value()
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
