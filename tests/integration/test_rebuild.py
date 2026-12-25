"""T-I-20: an empty database is built from the repository (NFA-19)."""

import importlib.util
from collections.abc import Callable
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from tests.corpus import ROOT, rpo_sections
from tests.integration.conftest import ALEMBIC

SPEC = importlib.util.spec_from_file_location("rebuild_db", ROOT / "tools" / "rebuild_db.py")
rebuild_db = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rebuild_db)


@pytest.fixture
def run(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    command.downgrade(ALEMBIC, "base")
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    return lambda *options: CliRunner().invoke(rebuild_db.app, options)


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0


def test_empty_database_is_filled_once(engine: Engine, run: Callable[..., Any]) -> None:
    result = run()
    assert result.exit_code == 0, result.output
    expected = len(rpo_sections())
    assert (count(engine, "sections"), count(engine, "section_embeddings")) == (expected, expected)

    refused = run()
    assert refused.exit_code == 1
    assert "nicht leer (1 Dokumente)" in refused.output

    forced = run("--force")
    assert forced.exit_code == 0, forced.output
    assert f"{expected} Vektoren berechnet" in forced.output


def test_changed_section_is_reported(
    engine: Engine, run: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = rebuild_db.snapshot("rpo-2026") | {"rpo-2026:§23.1": "0"}
    monkeypatch.setattr(rebuild_db, "snapshot", lambda _: expected)
    result = run()
    assert result.exit_code == 1
    assert "anderer Text: rpo-2026:§23.1" in result.output
