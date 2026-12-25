"""Query log."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class QueryLogEntry:
    """One answered request. It holds neither the question nor an address (NFA-10)."""

    request_id: str
    question_sha256: str
    """SHA-256 of the normalised question."""
    question_chars: int
    llm_mode: str
    answer_status: str
    abstain_reason: str | None
    error_code: str | None
    top_section_ids: tuple[str, ...]
    """The first five hits after fusion."""
    removed_statements: int
    timings_ms: Mapping[str, int]
    model: str | None
    prompt_version: str | None


class QueryLog(Protocol):
    def record(self, entry: QueryLogEntry) -> None: ...
