"""T-I-14: the query log holds neither the text of a question nor an address."""

import logging
from dataclasses import fields
from hashlib import sha256

import pytest
from sqlalchemy import Engine, create_engine, make_url, select, text
from typer.testing import CliRunner

from fundstelle.adapters.db.models import QueryLogRow
from fundstelle.adapters.db.query_log import SqlQueryLog
from fundstelle.cli import app
from fundstelle.ports.logging import QueryLogEntry

QUESTION = "wie oft darf ich eine prüfung wiederholen"
ENTRY = QueryLogEntry(
    request_id="c0ffee12",
    question_sha256=sha256(QUESTION.encode()).hexdigest(),
    question_chars=len(QUESTION),
    llm_mode="fake",
    answer_status="abstained",
    abstain_reason="no_relevant_section",
    error_code=None,
    top_section_ids=("rpo-2026:§23.1", "rpo-2026:§12.1"),
    removed_statements=0,
    timings_ms={"retrieval": 95, "total": 97},
    model=None,
    prompt_version=None,
)


def age(engine: Engine, request_id: str, days: int) -> None:
    statement = text(
        "UPDATE query_log SET created_at = now() - make_interval(days => :days)"
        " WHERE request_id = :request_id"
    )
    with engine.begin() as connection:
        connection.execute(statement, {"days": days, "request_id": request_id})


def test_entry_is_stored(engine: Engine) -> None:
    SqlQueryLog(engine).record(ENTRY)
    with engine.connect() as connection:
        [row] = connection.execute(select(QueryLogRow.__table__)).mappings()
    names = {field.name for field in fields(QueryLogEntry)}
    assert set(row) == names | {"id", "created_at"}
    assert row["top_section_ids"] == ["rpo-2026:§23.1", "rpo-2026:§12.1"]
    assert row["timings_ms"] == {"retrieval": 95, "total": 97}
    assert (row["question_chars"], row["abstain_reason"]) == (41, "no_relevant_section")
    assert (row["error_code"], row["model"]) == (None, None)
    assert "prüfung" not in str(dict(row)).lower()


def test_prune_deletes_old_entries_only(engine: Engine) -> None:
    log = SqlQueryLog(engine)
    for request_id, days in (("today", 0), ("last-week", 7), ("last-month", 31)):
        log.record(QueryLogEntry(**vars(ENTRY) | {"request_id": request_id}))
        age(engine, request_id, days)
    result = CliRunner().invoke(app, ["log", "prune", "--days", "30"])
    assert result.output == "Gelöscht: 1 Einträge des Protokolls, 0 erledigte Meldungen\n"
    assert log.prune(6) == 1
    assert log.prune(6) == 0
    with engine.connect() as connection:
        assert connection.scalars(select(QueryLogRow.request_id)).all() == ["today"]


def test_failure_does_not_reach_the_caller(
    test_database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    engine = create_engine(make_url(test_database_url).set(database="no_such_database"))
    with caplog.at_level(logging.ERROR):
        SqlQueryLog(engine).record(ENTRY)
    assert [record.message for record in caplog.records] == ["query_log_failed"]
