"""T-I-20 without a database: what is ingested, what is compared, what is refused."""

import importlib.util
import shlex
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import create_engine, text
from sqlalchemy.exc import InternalError, OperationalError
from sqlalchemy.pool import StaticPool
from typer.testing import CliRunner

from tests.corpus import ROOT, rpo_sections

SPEC = importlib.util.spec_from_file_location("rebuild_db", ROOT / "tools" / "rebuild_db.py")
rebuild_db = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rebuild_db)


def ingest_commands() -> list[list[str]]:
    workflow = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "retrieval-gate.yml").read_text(encoding="utf-8")
    )
    steps = workflow["jobs"]["retrieval-gate"]["steps"]
    commands = [shlex.split(step.get("run", "")) for step in steps]
    prefix = ["uv", "run", "fundstelle", "ingest"]
    return [command[4:] for command in commands if command[:4] == prefix]


def as_command(document: Any) -> list[str]:
    """The options of `fundstelle ingest` that differ from their defaults."""
    values = {field.name: getattr(document, field.name) for field in fields(document)}
    path = values.pop("path").relative_to(ROOT).as_posix()
    assert values.pop("activate") and not values.pop("dry_run")
    options = [
        [f"--{name.replace('_', '-')}", str(value)] for name, value in values.items() if value
    ]
    return [path, *(part for option in sorted(options) for part in option)]


def test_same_options_as_the_quality_gate() -> None:
    expected = []
    for path, *options in ingest_commands():
        pairs = sorted(zip(options[::2], options[1::2], strict=True))
        expected.append([path, *(part for pair in pairs for part in pair)])
    assert [as_command(document) for document in rebuild_db.DOCUMENTS] == expected


def test_whole_corpus_is_ingested() -> None:
    corpus = set((ROOT / "data" / "corpus").glob("*.pdf"))
    assert {document.path for document in rebuild_db.DOCUMENTS} == corpus


def test_snapshot_matches_the_sections() -> None:
    stored = {s.section_id: rebuild_db.checksum(s.text) for s in rpo_sections()}
    assert rebuild_db.differences(stored, rebuild_db.snapshot("rpo-2026")) == []


def test_differences_are_named() -> None:
    stored = {"a": "1", "b": "2", "d": "4"}
    assert rebuild_db.differences(stored, {"a": "1", "b": "3", "c": "5"}) == [
        "fehlt: c",
        "unerwartet: d",
        "anderer Text: b",
    ]


@pytest.mark.parametrize(
    ("statements", "content"),
    [
        ([], None),
        (["CREATE TABLE alembic_version (v text)"], None),
        (["CREATE TABLE documents (id int)"], None),
        (["CREATE TABLE documents (id int)", "INSERT INTO documents VALUES (1)"], "1 Dokumente"),
        (["CREATE TABLE scans (id int)"], "Tabellen einer anderen Anwendung"),
    ],
)
def test_only_an_empty_database_is_filled(statements: list[str], content: str | None) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    assert rebuild_db.content_of(engine) == content


ADDRESS = "postgresql+psycopg://owner:geheim@db.example:5432/fundstelle"
CAUSE = Exception(f'connection to server at "db.example" failed, {ADDRESS}')


@pytest.mark.parametrize(
    ("address", "error", "message"),
    [
        (ADDRESS, OperationalError("SELECT 1", {}, CAUSE), "Datenbank nicht erreichbar"),
        (ADDRESS, InternalError("SELECT 1", {}, CAUSE), "Datenbankfehler InternalError"),
        ("postgresql://owner:geheim@db.example/x", None, "postgresql+psycopg://"),
        ("postgresql+psycopg://owner:geheim@db.example:port/x", None, "keine gültige Adresse"),
        ("geheim@db.example", None, "keine gültige Adresse"),
    ],
)
def test_address_is_never_printed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    address: str,
    error: Exception | None,
    message: str,
) -> None:
    def fail(_: Any) -> None:
        raise error or AssertionError("no connection expected")

    monkeypatch.chdir(tmp_path)  # without the .env file of a developer
    monkeypatch.setenv("FUNDSTELLE_DATABASE_URL", address)
    monkeypatch.setattr(rebuild_db, "content_of", fail)
    result = CliRunner().invoke(rebuild_db.app, [])
    assert result.exit_code == 1
    assert message in result.output
    assert "geheim" not in result.output
    assert "db.example" not in result.output
