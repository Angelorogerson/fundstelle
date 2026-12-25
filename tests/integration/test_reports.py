"""T-I-19: a report holds the reason and the sections, but nothing a person typed."""

from dataclasses import replace

import pytest
from sqlalchemy import Engine, select, text
from typer.testing import CliRunner

from fundstelle.adapters.db.models import AnswerReportRow
from fundstelle.adapters.db.query_log import SqlQueryLog
from fundstelle.adapters.db.reports import SqlReportRepository
from fundstelle.cli import app
from fundstelle.domain.answer import AnswerStatus
from fundstelle.domain.reports import ReportReason
from tests.integration.test_query_log import ENTRY

ANSWERED = replace(
    ENTRY,
    answer_status="answered",
    abstain_reason=None,
    model="test-model",
    prompt_version="answer_v1",
)


@pytest.fixture
def reports(engine: Engine) -> SqlReportRepository:
    SqlQueryLog(engine).record(ANSWERED)
    return SqlReportRepository(engine)


def closed_days_ago(engine: Engine, report_id: int, days: int) -> None:
    statement = text(
        "UPDATE answer_reports SET resolved_at = now() - make_interval(days => :days)"
        " WHERE id = :id"
    )
    with engine.begin() as connection:
        connection.execute(statement, {"days": days, "id": report_id})


def test_report_is_stored_without_the_question(
    engine: Engine, reports: SqlReportRepository
) -> None:
    assert reports.add("c0ffee12", ReportReason.WRONG)
    with engine.connect() as connection:
        [row] = connection.execute(select(AnswerReportRow.__table__)).mappings()
    assert set(row) == {
        "id",
        "created_at",
        "request_id",
        "reason",
        "answer_status",
        "section_ids",
        "model",
        "prompt_version",
        "resolved_at",
    }
    assert (row["request_id"], row["reason"]) == ("c0ffee12", "wrong")
    assert row["section_ids"] == ["rpo-2026:§23.1", "rpo-2026:§12.1"]
    assert (row["answer_status"], row["model"]) == ("answered", "test-model")
    assert (row["prompt_version"], row["resolved_at"]) == ("answer_v1", None)
    content = str(dict(row)).lower()
    assert "prüfung" not in content
    assert ENTRY.question_sha256 not in content


def test_same_report_is_stored_once(reports: SqlReportRepository) -> None:
    for reason in (ReportReason.WRONG, ReportReason.WRONG, ReportReason.UNCLEAR):
        assert reports.add("c0ffee12", reason)
    found = reports.list_reports(include_closed=True)
    assert [report.reason for report in found] == [ReportReason.WRONG, ReportReason.UNCLEAR]
    # Reporting again does not open a closed report.
    assert reports.close(found[0].id)
    assert reports.add("c0ffee12", ReportReason.WRONG)
    assert [r.reason for r in reports.list_reports(include_closed=False)] == [ReportReason.UNCLEAR]


def test_unknown_or_forgotten_answer(engine: Engine, reports: SqlReportRepository) -> None:
    assert not reports.add("deadbeef", ReportReason.WRONG)
    assert reports.add("c0ffee12", ReportReason.WRONG)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM query_log"))
    assert not reports.add("c0ffee12", ReportReason.OTHER)
    # The report does not need the log any more.
    [report] = reports.list_reports(include_closed=False)
    assert report.answer_status is AnswerStatus.ANSWERED
    assert report.section_ids == ENTRY.top_section_ids


def test_latest_answer_counts_if_a_client_reuses_its_id(
    engine: Engine, reports: SqlReportRepository
) -> None:
    SqlQueryLog(engine).record(replace(ENTRY, top_section_ids=("rpo-2026:§9.1",)))
    assert reports.add("c0ffee12", ReportReason.OTHER)
    [report] = reports.list_reports(include_closed=False)
    assert report.section_ids == ("rpo-2026:§9.1",)
    assert (report.answer_status, report.model) == (AnswerStatus.ABSTAINED, None)


def test_closing_twice_keeps_the_first_time(engine: Engine, reports: SqlReportRepository) -> None:
    reports.add("c0ffee12", ReportReason.WRONG)
    [report] = reports.list_reports(include_closed=False)
    closed_days_ago(engine, report.id, 5)
    [before] = reports.list_reports(include_closed=True)
    assert reports.close(report.id)
    assert reports.list_reports(include_closed=True) == [before]
    assert not reports.close(report.id + 1)


def test_only_old_closed_reports_are_deleted(engine: Engine, reports: SqlReportRepository) -> None:
    for reason in (ReportReason.WRONG, ReportReason.OUTDATED, ReportReason.UNCLEAR):
        reports.add("c0ffee12", reason)
    old, recent, still_open = reports.list_reports(include_closed=False)
    closed_days_ago(engine, old.id, 31)
    closed_days_ago(engine, recent.id, 7)
    with engine.begin() as connection:
        connection.execute(text("UPDATE answer_reports SET created_at = now() - interval '1 year'"))
    result = CliRunner().invoke(app, ["log", "prune", "--days", "30"])
    assert result.output == "Gelöscht: 0 Einträge des Protokolls, 1 erledigte Meldungen\n"
    left = [report.id for report in reports.list_reports(include_closed=True)]
    assert left == [recent.id, still_open.id]


def test_commands(reports: SqlReportRepository) -> None:
    reports.add("c0ffee12", ReportReason.WRONG)
    [report] = reports.list_reports(include_closed=False)
    runner = CliRunner()
    listed = runner.invoke(app, ["reports", "list"])
    assert listed.exit_code == 0, listed.output
    assert "falsch | Antwort | rpo-2026:§23.1, rpo-2026:§12.1 | test-model" in listed.output
    assert runner.invoke(app, ["reports", "close", str(report.id)]).exit_code == 0
    assert runner.invoke(app, ["reports", "list"]).output == "Keine offenen Meldungen\n"
    assert "erledigt am" in runner.invoke(app, ["reports", "list", "--all"]).output
