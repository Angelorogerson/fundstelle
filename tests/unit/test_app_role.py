"""The restricted role without a database (T-S-10 checks it on a real one)."""

import psycopg
import pytest
from sqlalchemy import create_engine
from typer.testing import CliRunner

from fundstelle import bootstrap
from fundstelle.adapters.db import app_role
from fundstelle.adapters.db.models import Base
from fundstelle.cli import app

PASSWORD = "only-for-this-test-" + "0" * 10


@pytest.fixture
def attempts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every attempt to connect; none of them succeeds."""
    seen: list[str] = []

    def connect() -> psycopg.Connection:
        seen.append("connect")
        raise psycopg.OperationalError("connection refused")

    engine = create_engine("postgresql+psycopg://", creator=connect)
    monkeypatch.setattr(bootstrap, "_engine", lambda settings: engine)
    return seen


def test_every_table_has_a_decision_about_its_rights() -> None:
    assert Base.metadata.tables.keys() <= app_role.TABLE_RIGHTS.keys()


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("", "FUNDSTELLE_APP_ROLE_PASSWORD fehlt"),
        ("too-short", "mindestens 24 Zeichen"),
        ("quotes-and-spaces ' are-not-allowed", "Erlaubt sind"),
    ],
)
def test_unusable_password_is_refused_before_connecting(
    attempts: list[str], monkeypatch: pytest.MonkeyPatch, password: str, message: str
) -> None:
    monkeypatch.setenv("FUNDSTELLE_APP_ROLE_PASSWORD", password)
    result = CliRunner().invoke(app, ["db", "app-role"])
    assert result.exit_code == 1
    assert message in result.output
    assert not password or password not in result.output
    assert attempts == []


def test_unreachable_database_is_named(
    attempts: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNDSTELLE_APP_ROLE_PASSWORD", PASSWORD)
    result = CliRunner().invoke(app, ["db", "app-role"])
    assert result.exit_code == 1
    assert "Datenbank nicht erreichbar" in result.output
    assert PASSWORD not in result.output
    assert attempts == ["connect"]
