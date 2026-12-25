"""T-S-10: the role of the running service has the least rights it can work with.

Everything happens in a database of its own, whose owner is no superuser, as on Neon, and
then once more with a superuser, as with docker compose. Roles belong to the whole server:
the tests delete `fundstelle_app` before and after. PostgreSQL refuses that, and the tests
fail, if another database on the same server uses this role.
"""

import os
from collections.abc import Iterator
from datetime import date
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import ProgrammingError
from typer.testing import CliRunner

from fundstelle import bootstrap
from fundstelle.adapters.db.models import Base
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.usage import SqlUsageCounter
from fundstelle.adapters.db.vector import SqlEmbeddingRepository
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.cli import app
from fundstelle.config import load_settings
from fundstelle.services.index import IndexService
from tests.corpus import ROOT
from tests.integration.test_ingest import REQUEST, service
from tests.unit.test_ask import Catalog

DATABASE = "fundstelle_role_test"
OWNER = "fundstelle_role_owner"
ROLE = "fundstelle_app"

# Written out once more, so that a wider right in the code needs a second decision here.
RIGHTS = {
    "documents": {"SELECT"},
    "sections": {"SELECT"},
    "section_embeddings": {"SELECT"},
    "query_log": {"SELECT", "INSERT", "DELETE"},
    "llm_usage": {"SELECT", "INSERT", "UPDATE"},
    "answer_reports": {"SELECT", "INSERT", "DELETE"},
    "rate_counters": {"SELECT", "INSERT", "UPDATE", "DELETE"},
}

FORBIDDEN = (
    "INSERT INTO documents (doc_key) VALUES ('rpo-2030')",
    "UPDATE documents SET is_active = false",
    "DELETE FROM documents",
    "INSERT INTO sections (section_id) VALUES ('rpo-2030:§1')",
    "UPDATE sections SET text = 'anders'",
    "DELETE FROM sections",
    "UPDATE section_embeddings SET dimension = 1",
    "UPDATE query_log SET question_chars = 0",
    "DELETE FROM llm_usage",
    "TRUNCATE rate_counters",
    "SELECT version_num FROM alembic_version",
    "CREATE TABLE extra (id integer)",
    "CREATE TEMPORARY TABLE extra (id integer)",
    "CREATE SCHEMA extra",
    "ALTER TABLE documents ADD COLUMN extra integer",
    "DROP TABLE rate_counters",
    "CREATE ROLE extra",
    f"SET ROLE {OWNER}",
)


def run(engine: Engine, *statements: str) -> None:
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def command(*arguments: str) -> str:
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == 0, result.output
    assert os.environ["FUNDSTELLE_APP_ROLE_PASSWORD"] not in result.output
    return result.output


def refused(*arguments: str) -> str:
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == 1, result.output
    assert os.environ["FUNDSTELLE_APP_ROLE_PASSWORD"] not in result.output
    return result.output


@pytest.fixture
def admin(test_database_url: str) -> Iterator[Engine]:
    """The superuser of the test server. Databases are created outside of a transaction."""
    engine = create_engine(test_database_url, isolation_level="AUTOCOMMIT")
    clean_up = (
        f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)",
        f"DROP ROLE IF EXISTS {ROLE}",
        f"DROP ROLE IF EXISTS {OWNER}",
    )
    run(engine, *clean_up)
    yield engine
    run(engine, *clean_up)
    engine.dispose()


@pytest.fixture(params=["CREATEROLE", "SUPERUSER"])
def owner(
    admin: Engine, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[Engine]:
    """An empty database and its owner, to whom the settings point."""
    password = token_urlsafe(24)
    run(
        admin,
        f"CREATE ROLE {OWNER} LOGIN {request.param} PASSWORD '{password}'",
        f"CREATE DATABASE {DATABASE} OWNER {OWNER}",
    )
    url = admin.url.set(database=DATABASE)
    # Neon lets the owner do this, a plain PostgreSQL only a superuser.
    superuser = create_engine(url)
    run(superuser, "CREATE EXTENSION vector")
    superuser.dispose()

    owner_url = url.set(username=OWNER, password=password)
    monkeypatch.setenv("FUNDSTELLE_DATABASE_URL", owner_url.render_as_string(hide_password=False))
    monkeypatch.setenv("FUNDSTELLE_APP_ROLE_PASSWORD", token_urlsafe(24))
    monkeypatch.chdir(ROOT)
    engine = create_engine(owner_url)
    yield engine
    engine.dispose()


def role_url(owner: Engine) -> str:
    password = os.environ["FUNDSTELLE_APP_ROLE_PASSWORD"]
    return owner.url.set(username=ROLE, password=password).render_as_string(hide_password=False)


@pytest.fixture
def restricted(owner: Engine) -> Iterator[Engine]:
    """Connected as `fundstelle_app` after the two commands of the operator."""
    assert "Rechte der Rolle fundstelle_app gesetzt" in command("db", "upgrade")
    assert "Rolle fundstelle_app eingerichtet" in command("db", "app-role")
    engine = create_engine(role_url(owner))
    yield engine
    engine.dispose()


def rights(engine: Engine) -> dict[str, set[str]]:
    query = text(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants"
        " WHERE grantee = :role"
    )
    found: dict[str, set[str]] = {}
    with engine.connect() as connection:
        for table, privilege in connection.execute(query, {"role": ROLE}):
            found.setdefault(table, set()).add(privilege)
    return found


def expected_rights() -> dict[str, set[str]]:
    return {table: RIGHTS[table] for table in Base.metadata.tables}


def can_log_in(admin: Engine) -> bool | None:
    """None if the role does not exist."""
    query = text("SELECT rolcanlogin FROM pg_roles WHERE rolname = :role")
    with admin.connect() as connection:
        return connection.scalar(query, {"role": ROLE})


def test_role_has_these_rights_only(restricted: Engine) -> None:
    assert rights(restricted) == expected_rights()
    for statement in FORBIDDEN:
        with pytest.raises(ProgrammingError) as caught:
            run(restricted, statement)
        assert caught.value.orig.sqlstate == "42501", statement  # insufficient_privilege


def test_application_works_as_this_role(
    owner: Engine, restricted: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    service(SqlDocumentRepository(owner)).ingest(REQUEST)
    IndexService(FakeEmbedder(), SqlEmbeddingRepository(owner)).index()
    monkeypatch.setenv("FUNDSTELLE_DATABASE_URL", role_url(owner))
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    monkeypatch.setattr(bootstrap, "build_catalog", lambda settings: Catalog())
    client = TestClient(bootstrap.build_app())

    assert client.get("/ready").status_code == 200
    answer = client.post("/api/v1/ask", json={"question": "Was steht in § 3a?"})
    assert answer.status_code == 200
    assert answer.json()["answer_status"] == "answered"
    assert client.get("/api/v1/search", params={"q": "Freiversuch"}).status_code == 200

    # Both adapters survive a failure, so only the rows prove that they were allowed to write.
    with restricted.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM query_log")) == 1
        assert connection.scalar(text("SELECT sum(requests) FROM rate_counters")) == 2
    usage = SqlUsageCounter(restricted)
    day = date(2027, 3, 1)
    assert [usage.try_consume(day, "openai_compat", 2) for _ in range(3)] == [True, True, False]
    # The service deletes under this role as well, without a person asking for it.
    assert bootstrap.delete_expired(load_settings()) == {
        "query_log": 0,
        "answer_reports": 0,
        "rate_counters": 0,
    }


def test_commands_can_be_repeated(
    owner: Engine, restricted: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later migration adds a table, and somebody has granted too much by hand."""
    run(
        owner,
        f"GRANT UPDATE ON documents TO {ROLE}",
        "DROP TABLE llm_usage",
        "CREATE TABLE llm_usage (day date, provider text, requests integer NOT NULL,"
        " PRIMARY KEY (day, provider))",
    )
    assert rights(restricted) != expected_rights()
    command("db", "upgrade")
    assert rights(restricted) == expected_rights()

    monkeypatch.setenv("FUNDSTELLE_APP_ROLE_PASSWORD", token_urlsafe(24))
    command("db", "app-role")
    renewed = create_engine(role_url(owner))
    assert rights(renewed) == expected_rights()
    renewed.dispose()


def test_nothing_is_set_up_without_tables(owner: Engine, admin: Engine) -> None:
    assert "Bitte zuerst 'fundstelle db upgrade' ausführen" in refused("db", "app-role")
    assert can_log_in(admin) is None


def test_role_with_rights_of_another_role_is_refused(owner: Engine, admin: Engine) -> None:
    command("db", "upgrade")
    assert can_log_in(admin) is False
    run(admin, f"GRANT pg_read_all_data TO {ROLE}")
    assert "mehr Rechte als vorgesehen" in refused("db", "app-role")
    assert can_log_in(admin) is False


@pytest.mark.parametrize("owner", ["NOCREATEROLE"], indirect=True)
def test_migration_works_without_the_right_to_create_roles(owner: Engine, admin: Engine) -> None:
    assert "Die Rolle fundstelle_app fehlt" in command("db", "upgrade")
    assert can_log_in(admin) is None
    assert "SQLSTATE 42501" in refused("db", "app-role")
