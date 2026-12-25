"""Log lines as JSON on stdout (06, section 10).

A line never holds a question, an address or a setting. That is why the text of an
exception is left out: a database error, for example, quotes the parameters of its query.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from traceback import StackSummary, walk_tb

REQUEST_ID: ContextVar[str | None] = ContextVar("request_id", default=None)
_FRAMES = 8


class JsonFormatter(logging.Formatter):
    """The message is the name of the event; `extra={"fields": {...}}` adds details."""

    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "event": record.getMessage(),
            "request_id": REQUEST_ID.get(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info and record.exc_info[1]:
            line |= _describe(record.exc_info[1])
        return json.dumps(line, default=str)


class _StdoutHandler(logging.Handler):
    """Looks up stdout for every line, because a test may have replaced it."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            print(self.format(record), flush=True)
        except Exception:
            # `handleError` would print the logged exception with its text, which may hold the
            # question. The line itself cannot be printed, so nothing else is left to do.
            print('{"event": "log_line_failed"}', file=sys.stderr)


def configure(level: str) -> None:
    """Send the lines of this program and of the server to stdout, without the access log."""
    handler = _StdoutHandler()
    handler.setFormatter(JsonFormatter())
    for name in ("fundstelle", "uvicorn"):
        logger = logging.getLogger(name)
        logger.handlers = [handler]
        logger.setLevel(level.upper())
    # Its lines show the address of the client and the query string with the question.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
    # At INFO they write the address of the model provider, which holds an account id.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _describe(error: BaseException) -> dict[str, object]:
    kinds = [type(error).__name__]
    cause = error.__cause__
    while cause is not None and len(kinds) < _FRAMES:
        kinds.append(type(cause).__name__)
        cause = cause.__cause__
    frames = StackSummary.extract(walk_tb(error.__traceback__), lookup_lines=False)
    places = [f"{Path(frame.filename).name}:{frame.lineno} {frame.name}" for frame in frames]
    return {"error": kinds, "at": places[-_FRAMES:]}
