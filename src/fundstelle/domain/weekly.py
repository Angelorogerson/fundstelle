"""Weekly overview for the operator: counts and times, never a question (13, AP-7.14)."""

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from fundstelle.domain.answer import AbstainReason, AnswerStatus, ErrorCode
from fundstelle.domain.reports import ReportReason

FEWEST_SHOWN = 5
_SHOWN_SECTIONS = 10

_STATUSES: Mapping[str, str] = {
    AnswerStatus.ANSWERED: "beantwortet",
    AnswerStatus.ABSTAINED: "Enthaltung",
    AnswerStatus.ERROR: "Fehler",
}
_REASONS: Mapping[str, str] = {
    AbstainReason.NO_RELEVANT_SECTION: "keine passende Stelle gefunden",
    AbstainReason.MODEL_DECLINED: "Stellen beantworten die Frage nicht",
    AbstainReason.INSUFFICIENT_CITATIONS: "keine Aussage mit gültigem Beleg",
    AbstainReason.SECTION_BLOCKED: "Paragraf gesperrt",
}
_ERRORS: Mapping[str, str] = {
    ErrorCode.MODEL_UNAVAILABLE: "Sprachmodell nicht erreichbar",
    ErrorCode.MODEL_TIMEOUT: "Sprachmodell zu langsam",
    ErrorCode.INVALID_MODEL_OUTPUT: "Sprachmodell antwortet ungültig",
    ErrorCode.QUOTA_EXHAUSTED: "Tageskontingent aufgebraucht",
    ErrorCode.NO_RECORDING: "keine Aufzeichnung",
}
_REPORTS: Mapping[str, str] = {
    ReportReason.WRONG: "falsch",
    ReportReason.OUTDATED: "veraltet",
    ReportReason.UNCLEAR: "unklar",
    ReportReason.OTHER: "sonstiges",
}
_PHASES = {"retrieval": "Suche", "llm": "Sprachmodell", "total": "gesamt"}


@dataclass(frozen=True)
class LoggedAnswer:
    """What the overview reads of a log entry: neither the checksum nor the request id."""

    day: date
    status: str
    abstain_reason: str | None
    error_code: str | None
    top_section_ids: tuple[str, ...]
    removed_statements: int
    timings_ms: Mapping[str, int]


@dataclass(frozen=True)
class DayCount:
    day: date
    questions: int
    model_calls: int


@dataclass(frozen=True)
class Duration:
    median_ms: int
    p95_ms: int


@dataclass(frozen=True)
class SectionCount:
    section_id: str
    questions: int | None
    """None stands for fewer than `FEWEST_SHOWN`, so that nobody can be recognised."""


@dataclass(frozen=True)
class WeeklyOverview:
    days: tuple[DayCount, ...]
    daily_limit: int
    days_at_limit: int
    statuses: Mapping[str, int]
    abstain_reasons: Mapping[str, int]
    error_codes: Mapping[str, int]
    durations: Mapping[str, Duration]
    removed_statements: int
    sections: tuple[SectionCount, ...]
    """Found most often for answered questions; the log does not know the cited ones."""
    answer_reports: Mapping[str, int]
    """By reason."""


def summarize(
    days: Sequence[date],
    answers: Sequence[LoggedAnswer],
    model_calls: Mapping[date, int],
    reports: Sequence[str],
    daily_limit: int,
) -> WeeklyOverview:
    per_day = Counter(answer.day for answer in answers)
    return WeeklyOverview(
        days=tuple(DayCount(day, per_day[day], model_calls.get(day, 0)) for day in days),
        daily_limit=daily_limit,
        days_at_limit=sum(0 < daily_limit <= model_calls.get(day, 0) for day in days),
        statuses=_counted(answer.status for answer in answers),
        abstain_reasons=_counted(answer.abstain_reason for answer in answers),
        error_codes=_counted(answer.error_code for answer in answers),
        durations=_durations([answer.timings_ms for answer in answers]),
        removed_statements=sum(answer.removed_statements for answer in answers),
        sections=_most_found(answers),
        answer_reports=_counted(reports),
    )


def _counted(values: Iterable[str | None]) -> dict[str, int]:
    return dict(Counter(value for value in values if value is not None).most_common())


def _durations(timings: Sequence[Mapping[str, int]]) -> dict[str, Duration]:
    by_phase = {
        phase: sorted(timing[phase] for timing in timings if phase in timing) for phase in _PHASES
    }
    return {
        phase: Duration(_percentile(values, 0.5), _percentile(values, 0.95))
        for phase, values in by_phase.items()
        if values
    }


def _percentile(ordered: Sequence[int], share: float) -> int:
    """Nearest rank."""
    return ordered[math.ceil(share * len(ordered)) - 1]


def _most_found(answers: Sequence[LoggedAnswer]) -> tuple[SectionCount, ...]:
    found = Counter(
        section_id
        for answer in answers
        if answer.status == AnswerStatus.ANSWERED
        for section_id in set(answer.top_section_ids)
    )
    shown = [
        SectionCount(section_id, count if count >= FEWEST_SHOWN else None)
        for section_id, count in found.most_common(_SHOWN_SECTIONS)
    ]
    # Small numbers in alphabetical order, because their order would give them away.
    return tuple(sorted(shown, key=lambda section: (-(section.questions or 0), section.section_id)))


def format_weekly(overview: WeeklyOverview) -> str:
    days = overview.days
    questions = sum(day.questions for day in days)
    calls = sum(day.model_calls for day in days)
    lines = [
        f"Wochenübersicht {_date(days[0].day)} bis {_date(days[-1].day)}, Tage nach UTC",
        "",
        "Tag        | Fragen | Modellaufrufe",
        *(f"{_date(day.day)} | {day.questions:6} | {day.model_calls:13}" for day in days),
        f"Summe      | {questions:6} | {calls:13}",
        f"Tageslimit von {overview.daily_limit} Modellaufrufen erreicht:"
        f" an {overview.days_at_limit} von {len(days)} Tagen",
        *_group("Zustände", overview.statuses, _STATUSES),
        *_group("Gründe der Enthaltungen", overview.abstain_reasons, _REASONS),
        *_group("Fehler", overview.error_codes, _ERRORS),
        "",
        "Zeiten (Median | 95 % der Fragen höchstens):",
        *(
            f"- {_PHASES[phase]}: {_seconds(duration.median_ms)} | {_seconds(duration.p95_ms)}"
            for phase, duration in overview.durations.items()
        ),
        *([] if overview.durations else ["- keine"]),
        "",
        f"Ohne gültigen Beleg entfernte Aussagen: {overview.removed_statements}",
        "",
        "Bei beantworteten Fragen am häufigsten gefundene Abschnitte (Zahl der Fragen):",
        *(
            f"- {section.section_id}: {section.questions or f'unter {FEWEST_SHOWN}'}"
            for section in overview.sections
        ),
        *([] if overview.sections else ["- keine"]),
        *_group("Meldungen zu Antworten", overview.answer_reports, _REPORTS),
    ]
    return "\n".join(lines)


def _group(title: str, counts: Mapping[str, int], names: Mapping[str, str]) -> list[str]:
    entries = [f"- {names.get(key, key)}: {count}" for key, count in counts.items()]
    return ["", f"{title}:", *(entries or ["- keine"])]


def _date(day: date) -> str:
    return f"{day:%d.%m.%Y}"


def _seconds(milliseconds: int) -> str:
    return f"{milliseconds / 1000:.1f} s".replace(".", ",")
