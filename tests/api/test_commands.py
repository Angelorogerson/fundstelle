"""Commands `fundstelle serve`, `fundstelle log prune` and `fundstelle reports`."""

import pytest
from typer.testing import CliRunner

from fundstelle import cli
from fundstelle.config import Settings
from fundstelle.domain.reports import ReportReason
from tests.api.standins import FakeReports


@pytest.fixture
def uvicorn_options(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    seen: dict[str, object] = {}
    monkeypatch.setattr("uvicorn.run", lambda target, **options: seen.update(options, app=target))
    monkeypatch.setenv("FUNDSTELLE_ENV", "local")
    return seen


def test_serve_starts_the_application(uvicorn_options: dict[str, object]) -> None:
    result = CliRunner().invoke(cli.app, ["serve", "--host", "0.0.0.0", "--port", "10000"])
    assert result.exit_code == 0, result.output
    assert uvicorn_options["app"] == "fundstelle.bootstrap:build_app"
    assert uvicorn_options["factory"] is True
    assert (uvicorn_options["host"], uvicorn_options["port"]) == ("0.0.0.0", 10000)


def test_serve_never_logs_address_and_query(uvicorn_options: dict[str, object]) -> None:
    CliRunner().invoke(cli.app, ["serve"])
    assert uvicorn_options["access_log"] is False
    assert uvicorn_options["log_config"] is None


@pytest.mark.parametrize(
    ("env", "trusted"), [("local", False), ("ci", False), ("production", True)]
)
def test_proxy_headers_count_in_public_only(
    uvicorn_options: dict[str, object], monkeypatch: pytest.MonkeyPatch, env: str, trusted: bool
) -> None:
    monkeypatch.setenv("FUNDSTELLE_ENV", env)
    CliRunner().invoke(cli.app, ["serve"])
    assert uvicorn_options["proxy_headers"] is trusted
    assert uvicorn_options["forwarded_allow_ips"] == ("*" if trusted else None)


def test_serve_names_a_wrong_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real server is asked here; it gives up before it opens the port."""
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "ollama")
    monkeypatch.setenv("FUNDSTELLE_LLM_FALLBACK_MODE", "fake")
    result = CliRunner().invoke(cli.app, ["serve"])
    assert result.exit_code == 1
    assert "FUNDSTELLE_LLM_FALLBACK_MODE ist nur bei LLM_MODE=replay erlaubt" in result.output


@pytest.fixture
def reports(monkeypatch: pytest.MonkeyPatch) -> FakeReports:
    found = FakeReports("c0ffee12")
    monkeypatch.setattr(cli, "build_reports", lambda settings: found)
    return found


def test_prune_passes_on_the_days(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[int | None] = []

    def delete(settings: Settings, days: int | None) -> dict[str, int]:
        asked.append(days)
        return {"query_log": 4, "answer_reports": 1, "rate_counters": 9}

    monkeypatch.setattr(cli, "delete_expired", delete)
    assert run("log", "prune") == (
        0,
        "Gelöscht: 4 Einträge des Protokolls, 1 erledigte Meldungen\n",
    )
    assert run("log", "prune", "--days", "7")[0] == 0
    assert run("log", "prune", "--days", "0")[0] == 2
    assert asked == [None, 7]


def run(*arguments: str) -> tuple[int, str]:
    result = CliRunner().invoke(cli.app, list(arguments))
    return result.exit_code, result.output


def test_reports_are_listed_and_closed(reports: FakeReports) -> None:
    assert run("reports", "list") == (0, "Keine offenen Meldungen\n")
    assert run("reports", "list", "--all") == (0, "Keine Meldungen\n")
    for reason in ReportReason:
        reports.add("c0ffee12", reason)
    line = (
        "1 | 15.01.2027 12:30 UTC | falsch | Antwort | rpo-2026:§23.1, rpo-2026:§12.1"
        " | fake | answer_v1 | Anfrage c0ffee12 | "
    )
    code, output = run("reports", "list")
    assert code == 0
    assert output.splitlines()[0] == f"{line}offen"
    assert [row.split(" | ")[2] for row in output.splitlines()] == [
        "falsch",
        "veraltet",
        "unklar",
        "sonstiges",
    ]
    assert run("reports", "close", "1") == (0, "Meldung 1 ist erledigt\n")
    assert len(run("reports", "list")[1].splitlines()) == 3
    assert run("reports", "list", "--all")[1].splitlines()[0] == (
        f"{line}erledigt am 16.01.2027 00:00 UTC"
    )


def test_unknown_report_cannot_be_closed(reports: FakeReports) -> None:
    code, output = run("reports", "close", "7")
    assert code == 1
    assert "Eine Meldung mit der Nummer 7 gibt es nicht" in output
    assert run("reports", "close", "0")[0] == run("reports", "close", "x")[0] == 2
