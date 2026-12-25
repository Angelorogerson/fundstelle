"""AP-7.14: the weekly overview counts and never shows a question."""

import json
import re
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta

import pytest
from typer.testing import CliRunner

from fundstelle import cli
from fundstelle.config import Settings
from fundstelle.domain.weekly import LoggedAnswer, WeeklyOverview, format_weekly, summarize
from fundstelle.services.weekly import WeeklyService

MONDAY = date(2027, 3, 1)
WEEK = [MONDAY + timedelta(days=number) for number in range(7)]


def logged(
    day: date = MONDAY,
    status: str = "answered",
    *sections: str,
    reason: str | None = None,
    code: str | None = None,
    removed: int = 0,
    timings: Mapping[str, int] | None = None,
) -> LoggedAnswer:
    return LoggedAnswer(day, status, reason, code, sections, removed, timings or {"total": 100})


def overview(
    *answers: LoggedAnswer,
    calls: Mapping[date, int] | None = None,
    reports: tuple[str, ...] = (),
) -> WeeklyOverview:
    return summarize(WEEK, answers, calls or {}, reports, daily_limit=150)


def test_counts() -> None:
    result = overview(
        logged(removed=2),
        logged(removed=1),
        logged(WEEK[2], "abstained", reason="model_declined"),
        logged(WEEK[2], "error", code="model_timeout"),
        calls={MONDAY: 150, WEEK[2]: 149},
    )
    assert [day.questions for day in result.days] == [2, 0, 2, 0, 0, 0, 0]
    assert [day.model_calls for day in result.days] == [150, 0, 149, 0, 0, 0, 0]
    assert (result.daily_limit, result.days_at_limit) == (150, 1)
    assert result.statuses == {"answered": 2, "abstained": 1, "error": 1}
    assert result.abstain_reasons == {"model_declined": 1}
    assert result.error_codes == {"model_timeout": 1}
    assert result.removed_statements == 3


def test_no_day_reaches_a_limit_of_zero() -> None:
    assert summarize(WEEK, [], {}, [], daily_limit=0).days_at_limit == 0


def test_times() -> None:
    answers = [logged(timings={"retrieval": 10, "total": number}) for number in range(1, 21)]
    answers.append(logged(timings={"retrieval": 10, "llm": 900, "total": 21}))
    durations = overview(*answers).durations
    assert (durations["total"].median_ms, durations["total"].p95_ms) == (11, 20)
    assert (durations["llm"].median_ms, durations["llm"].p95_ms) == (900, 900)


def test_sections_with_few_questions_show_no_number() -> None:
    result = overview(
        *[logged(MONDAY, "answered", "rpo-2026:§23.1", "rpo-2026:§23.1")] * 5,
        *[logged(MONDAY, "answered", "rpo-2026:§9")] * 4,
        logged(MONDAY, "answered", "rpo-2026:§15.1"),
        *[logged(MONDAY, "abstained", "rpo-2026:§2")] * 9,
    )
    # §15.1 before §9: the order must not tell which of the small numbers is larger.
    assert [(section.section_id, section.questions) for section in result.sections] == [
        ("rpo-2026:§23.1", 5),
        ("rpo-2026:§15.1", None),
        ("rpo-2026:§9", None),
    ]
    text = format_weekly(result)
    assert "- rpo-2026:§23.1: 5" in text
    assert "- rpo-2026:§9: unter 5" in text


def test_text() -> None:
    text = format_weekly(
        overview(
            logged(removed=2, timings={"retrieval": 80, "llm": 14800, "total": 14950}),
            logged(WEEK[6], "abstained", reason="no_relevant_section", timings={"retrieval": 90}),
            logged(WEEK[6], "error", code="quota_exhausted"),
            calls={WEEK[6]: 151},
            reports=("wrong", "unclear", "wrong"),
        )
    )
    assert text.startswith("Wochenübersicht 01.03.2027 bis 07.03.2027, Tage nach UTC\n")
    for line in (
        "01.03.2027 |      1 |             0",
        "07.03.2027 |      2 |           151",
        "Summe      |      3 |           151",
        "Tageslimit von 150 Modellaufrufen erreicht: an 1 von 7 Tagen",
        "- beantwortet: 1",
        "- keine passende Stelle gefunden: 1",
        "- Tageskontingent aufgebraucht: 1",
        "- Sprachmodell: 14,8 s | 14,8 s",
        "Ohne gültigen Beleg entfernte Aussagen: 2",
        "- falsch: 2",
        "- unklar: 1",
    ):
        assert line in text.splitlines()


def test_a_quiet_week() -> None:
    text = format_weekly(overview())
    assert text.count("- keine") == 6
    assert "Summe      |      0 |             0" in text


class Statistics:
    def __init__(self) -> None:
        self.asked: list[tuple[date, date]] = []

    def answers(self, first: date, last: date) -> list[LoggedAnswer]:
        self.asked.append((first, last))
        return [logged(last, "answered", "rpo-2026:§23.1")]

    def model_calls(self, first: date, last: date) -> dict[date, int]:
        self.asked.append((first, last))
        return {last: 1}

    def report_reasons(self, first: date, last: date) -> list[str]:
        self.asked.append((first, last))
        return ["outdated"]


class Clock:
    def now(self) -> datetime:
        return datetime(2027, 3, 8, 0, 5, tzinfo=UTC)

    def monotonic(self) -> float:
        return 0


@pytest.mark.parametrize(("weeks", "first"), [(1, MONDAY), (4, date(2027, 2, 8))])
def test_only_full_days_count(weeks: int, first: date) -> None:
    statistics = Statistics()
    result = WeeklyService(statistics, Clock(), daily_limit=150).overview(weeks)
    assert statistics.asked == [(first, WEEK[6])] * 3
    assert len(result.days) == 7 * weeks
    assert (result.days[0].day, result.days[-1].day) == (first, WEEK[6])


@pytest.fixture
def without_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def build(settings: Settings) -> WeeklyService:
        return WeeklyService(Statistics(), Clock(), daily_limit=settings.llm_daily_limit)

    monkeypatch.setattr(cli, "build_weekly_service", build)
    monkeypatch.setenv("FUNDSTELLE_LLM_DAILY_LIMIT", "40")


def test_command(without_database: None) -> None:
    result = CliRunner().invoke(cli.app, ["stats", "weekly"])
    assert result.exit_code == 0, result.output
    assert "Tageslimit von 40 Modellaufrufen erreicht: an 0 von 7 Tagen" in result.output
    assert "Achtung" not in result.output


def test_command_as_json(without_database: None) -> None:
    result = CliRunner().invoke(cli.app, ["stats", "weekly", "--json"])
    content = json.loads(result.stdout)
    assert content["days"][-1] == {"day": "2027-03-07", "questions": 1, "model_calls": 1}
    assert content["sections"] == [{"section_id": "rpo-2026:§23.1", "questions": None}]
    assert content["answer_reports"] == {"outdated": 1}
    assert not re.search("sha256|question_chars|request_id", result.stdout)


def test_command_warns_about_deleted_days(without_database: None) -> None:
    result = CliRunner().invoke(cli.app, ["stats", "weekly", "--weeks", "5", "--json"])
    assert "Das Protokoll reicht nur 30 Tage zurück" in result.stderr
    assert len(json.loads(result.stdout)["days"]) == 35
