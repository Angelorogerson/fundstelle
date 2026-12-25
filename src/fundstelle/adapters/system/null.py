"""Adapters that do nothing, for commands and tests that need no storage."""

from fundstelle.ports.logging import QueryLogEntry


class NullQueryLog:
    def record(self, entry: QueryLogEntry) -> None:
        """Forget the entry."""
