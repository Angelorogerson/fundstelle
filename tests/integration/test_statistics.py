"""AP-7.14: the numbers of the weekly overview from a real database."""

from datetime import UTC, date, datetime

from sqlalchemy import Engine, create_engine, insert

from fundstelle.adapters.db.models import AnswerReportRow, LlmUsageRow, QueryLogRow
from fundstelle.adapters.db.statistics import SqlStatistics
from fundstelle.domain.weekly import LoggedAnswer

FIRST, LAST = date(2027, 3, 1), date(2027, 3, 7)


def store(engine: Engine, *times: datetime) -> None:
    rows = [
        {
            "created_at": time,
            "request_id": f"request-{number}",
            "question_sha256": "0" * 64,
            "question_chars": 41,
            "llm_mode": "fake",
            "answer_status": "abstained",
            "abstain_reason": "no_relevant_section",
            "error_code": None,
            "top_section_ids": ["rpo-2026:§23.1", "rpo-2026:§12.1"],
            "removed_statements": 1,
            "timings_ms": {"retrieval": 95, "total": 97},
            "model": None,
            "prompt_version": None,
        }
        for number, time in enumerate(times)
    ]
    with engine.begin() as connection:
        connection.execute(insert(QueryLogRow), rows)


def test_answers_of_full_days_in_utc(engine: Engine) -> None:
    store(
        engine,
        datetime(2027, 2, 28, 23, 59, 59, tzinfo=UTC),
        datetime(2027, 3, 1, tzinfo=UTC),
        datetime(2027, 3, 7, 23, 59, 59, tzinfo=UTC),
        datetime(2027, 3, 8, tzinfo=UTC),
    )
    expected = LoggedAnswer(
        day=FIRST,
        status="abstained",
        abstain_reason="no_relevant_section",
        error_code=None,
        top_section_ids=("rpo-2026:§23.1", "rpo-2026:§12.1"),
        removed_statements=1,
        timings_ms={"retrieval": 95, "total": 97},
    )
    found = SqlStatistics(engine).answers(FIRST, LAST)
    assert sorted(answer.day for answer in found) == [FIRST, LAST]
    assert expected in found


def test_days_do_not_depend_on_the_zone_of_the_session(
    engine: Engine, test_database_url: str
) -> None:
    store(engine, datetime(2027, 3, 1, 23, 30, tzinfo=UTC))
    berlin = create_engine(test_database_url, connect_args={"options": "-c timezone=Europe/Berlin"})
    [found] = SqlStatistics(berlin).answers(FIRST, LAST)
    berlin.dispose()
    assert found.day == FIRST


def test_model_calls_by_day(engine: Engine) -> None:
    rows = [
        {"day": date(2027, 2, 28), "provider": "openai_compat", "requests": 9},
        {"day": FIRST, "provider": "openai_compat", "requests": 150},
        {"day": LAST, "provider": "openai_compat", "requests": 3},
        {"day": LAST, "provider": "other", "requests": 4},
        {"day": date(2027, 3, 8), "provider": "openai_compat", "requests": 9},
    ]
    with engine.begin() as connection:
        connection.execute(insert(LlmUsageRow), rows)
    assert SqlStatistics(engine).model_calls(FIRST, LAST) == {FIRST: 150, LAST: 7}


def test_reasons_of_reports(engine: Engine) -> None:
    times = {
        "before": datetime(2027, 2, 28, 23, 59, 59, tzinfo=UTC),
        "first": datetime(2027, 3, 1, tzinfo=UTC),
        "last": datetime(2027, 3, 7, 23, 59, 59, tzinfo=UTC),
        "after": datetime(2027, 3, 8, tzinfo=UTC),
    }
    rows = [
        {
            "created_at": time,
            "request_id": request_id,
            "reason": "wrong" if request_id == "last" else "unclear",
            "answer_status": "answered",
            "section_ids": [],
        }
        for request_id, time in times.items()
    ]
    with engine.begin() as connection:
        connection.execute(insert(AnswerReportRow), rows)
    assert sorted(SqlStatistics(engine).report_reasons(FIRST, LAST)) == ["unclear", "wrong"]
