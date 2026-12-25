"""Error reports to Sentry without content (12, section 8).

A report says which error happened where, never with what: the text of an exception may
quote the question, an address or a key. The client is not registered with the SDK, so no
library can send anything through it, and no integration adds data of a request.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from traceback import walk_tb

from sentry_sdk import Client
from sentry_sdk.types import Event, Hint

from fundstelle import __version__
from fundstelle.config import ConfigurationError

_LOG = logging.getLogger(__name__)
_ERRORS = 8
_FRAMES = 100
_SECONDS_TO_SEND_THE_REST = 5


class RehearsalError(Exception):
    """Raised on purpose, to see whether a report arrives."""


class SentryHandler(logging.Handler):
    """Reports every logged exception once. Closing it, also at exit, sends what is left."""

    def __init__(self, dsn: str, environment: str, request_id: Callable[[], str | None]) -> None:
        # First, because logging closes every initialised handler at exit, even a broken one.
        try:
            self._client = Client(
                dsn,
                environment=environment,
                release=f"fundstelle@{__version__}",
                before_send=_allowed_only,
                default_integrations=False,
                auto_session_tracking=False,
                attach_stacktrace=False,
                send_client_reports=False,
                spotlight=False,
                server_name="",
                shutdown_timeout=_SECONDS_TO_SEND_THE_REST,
            )
        except ValueError:
            raise ConfigurationError(
                "FUNDSTELLE_SENTRY_DSN ist keine Adresse eines Sentry-Projekts"
            ) from None
        self._request_id = request_id
        super().__init__(logging.ERROR)

    def emit(self, record: logging.LogRecord) -> None:
        if not record.exc_info or record.exc_info[1] is None:
            return
        request_id = self._request_id()
        tags = {"request_id": request_id} if request_id else {}
        try:
            self._client.capture_event({"tags": tags}, {"exc_info": record.exc_info})
        except Exception:
            # `handleError` would print the reported exception together with its text.
            _LOG.error("error_report_failed")

    def close(self) -> None:
        self._client.close()
        super().close()


def _allowed_only(event: Event, hint: Hint) -> Event | None:
    """Build the report anew from what is allowed, whatever the SDK has collected."""
    if "exc_info" not in hint:
        return None
    return {
        "event_id": event["event_id"],
        "timestamp": event["timestamp"],
        "platform": "python",
        "level": "error",
        "release": event["release"],
        "environment": event["environment"],
        "tags": {key: value for key, value in event["tags"].items() if key == "request_id"},
        "exception": {"values": _described(hint["exc_info"][1])},
    }


def _described(error: BaseException | None) -> list[dict[str, object]]:
    """Type and place of the error and of its causes, the first cause first."""
    errors: list[dict[str, object]] = []
    while error is not None and len(errors) < _ERRORS:
        kind = type(error)
        errors.insert(
            0,
            {
                "type": kind.__name__,
                "module": kind.__module__,
                "stacktrace": {"frames": _frames(error)},
            },
        )
        error = error.__cause__ if error.__suppress_context__ else error.__context__
    return errors


def _frames(error: BaseException) -> list[dict[str, object]]:
    frames: list[dict[str, object]] = []
    for frame, line in walk_tb(error.__traceback__):
        module = str(frame.f_globals.get("__name__"))
        frames.append(
            {
                # Without the folder, which may hold the name of a user.
                "filename": Path(frame.f_code.co_filename).name,
                # The module of a template is its whole path.
                "module": module if module.replace(".", "").isidentifier() else None,
                "function": frame.f_code.co_qualname,
                "lineno": line,
                "in_app": module.startswith("fundstelle"),
            }
        )
    return frames[-_FRAMES:]
