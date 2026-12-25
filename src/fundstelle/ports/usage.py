"""Daily quota of an external language model (FR-AN-06)."""

from datetime import date
from typing import Protocol


class UsageCounter(Protocol):
    def try_consume(self, day: date, provider: str, limit: int) -> bool:
        """Count one call for the day; False, and nothing counted, if the limit is reached."""
        ...
