"""Reports on answers (US-23). There is no free text, so nobody can send a question by accident."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from fundstelle.domain.answer import AnswerStatus


class ReportReason(StrEnum):
    WRONG = "wrong"
    OUTDATED = "outdated"
    UNCLEAR = "unclear"
    OTHER = "other"


@dataclass(frozen=True)
class AnswerReport:
    """Everything but the reason was copied from the query log, which forgets it earlier."""

    id: int
    created_at: datetime
    request_id: str
    reason: ReportReason
    answer_status: AnswerStatus
    section_ids: tuple[str, ...]
    """The first five hits after fusion."""
    model: str | None
    prompt_version: str | None
    resolved_at: datetime | None
