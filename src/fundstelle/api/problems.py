"""Errors as problem details (RFC 9457): the one place that turns exceptions into responses."""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fundstelle.domain.errors import InvalidQuestionError, UnknownTopicError

MEDIA_TYPE = "application/problem+json"
TYPE_BASE = "https://angelorogerson.github.io/fundstelle/problems/"

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProblemType:
    """`name` is stable and English, the texts are German."""

    name: str
    status: int
    title: str
    detail: str


NOT_FOUND = ProblemType("not_found", 404, "Nicht gefunden", "Diese Adresse gibt es nicht.")
SECTION_NOT_FOUND = ProblemType(
    "section_not_found",
    404,
    "Abschnitt nicht gefunden",
    "Einen Abschnitt mit dieser Kennung gibt es nicht.",
)
METHOD_NOT_ALLOWED = ProblemType(
    "method_not_allowed",
    405,
    "Methode nicht erlaubt",
    "Diese Adresse unterstützt die verwendete HTTP-Methode nicht.",
)
CONTENT_TOO_LARGE = ProblemType(
    "content_too_large", 413, "Anfrage zu groß", "Die Anfrage enthält zu viele Daten."
)
UNSUPPORTED_MEDIA_TYPE = ProblemType(
    "unsupported_media_type",
    415,
    "Falscher Inhaltstyp",
    "Die Anfrage muss JSON sein (Content-Type: application/json).",
)
VALIDATION_ERROR = ProblemType(
    "validation_error", 422, "Ungültige Eingabe", "Die Anfrage ist ungültig."
)
RATE_LIMITED = ProblemType(
    "rate_limited", 429, "Zu viele Anfragen", "Zu viele Fragen in kurzer Zeit."
)
INTERNAL_ERROR = ProblemType(
    "internal_error",
    500,
    "Interner Fehler",
    "Es ist ein unerwarteter Fehler aufgetreten. Bitte versuche es später erneut.",
)
SERVICE_UNAVAILABLE = ProblemType(
    "service_unavailable",
    503,
    "Dienst nicht verfügbar",
    "Der Dienst ist gerade gestört. Bitte versuche es in einer Minute erneut.",
)

_BY_STATUS = {
    problem.status: problem
    for problem in (
        NOT_FOUND,
        METHOD_NOT_ALLOWED,
        CONTENT_TOO_LARGE,
        UNSUPPORTED_MEDIA_TYPE,
        VALIDATION_ERROR,
        RATE_LIMITED,
        INTERNAL_ERROR,
        SERVICE_UNAVAILABLE,
    )
}
# The framework says 400 to a body it cannot even decode; for the client that is the same.
_BY_STATUS[400] = VALIDATION_ERROR

_FIELD_MESSAGES = {
    "missing": "fehlt",
    "json_invalid": "kein gültiges JSON",
    "model_attributes_type": "kein JSON-Objekt",
    "string_type": "kein Text",
    "string_too_short": "zu kurz",
    "string_too_long": "zu lang",
    "string_pattern_mismatch": "enthält unzulässige Zeichen",
    "string_unicode": "enthält unzulässige Zeichen",
    "enum": "unbekannter Wert",
    "int_parsing": "keine ganze Zahl",
    "greater_than_equal": "zu klein",
    "less_than_equal": "zu groß",
}

_SCHEMA = {
    "type": "object",
    "required": ["type", "title", "status", "detail", "request_id"],
    "properties": {
        "type": {"type": "string", "format": "uri"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "request_id": {"type": "string"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "message"],
                "properties": {"field": {"type": "string"}, "message": {"type": "string"}},
            },
        },
    },
}


class ProblemError(Exception):
    """Raised by routes that answer with a problem."""

    def __init__(self, problem: ProblemType, detail: str | None = None) -> None:
        super().__init__(problem.name)
        self.problem = problem
        self.detail = detail


def documented(*problems: ProblemType) -> dict[int | str, dict[str, Any]]:
    """Describe problems of a route for the OpenAPI file."""
    return {
        problem.status: {
            "description": problem.title,
            "content": {MEDIA_TYPE: {"schema": _SCHEMA}},
        }
        for problem in problems
    }


def problem_response(
    request: Request,
    problem: ProblemType,
    *,
    detail: str | None = None,
    errors: Sequence[Mapping[str, str]] = (),
    headers: Mapping[str, str] | None = None,
) -> Response:
    """A page for a person if the pages have set `html_error`, otherwise problem details."""
    detail = detail or problem.detail
    response = _page(request, problem, detail)
    if response is None:
        body: dict[str, object] = {
            "type": TYPE_BASE + problem.name,
            "title": problem.title,
            "status": problem.status,
            "detail": detail,
            "request_id": request.state.request_id,
        }
        if errors:
            body["errors"] = list(errors)
        response = JSONResponse(body, problem.status, media_type=MEDIA_TYPE)
    response.headers.update(headers or {})
    return response


def _page(request: Request, problem: ProblemType, detail: str) -> Response | None:
    path = request.scope["path"]
    html_error = getattr(request.app.state, "html_error", None)
    if html_error is None or path.startswith("/api/") or path in {"/health", "/ready"}:
        return None
    try:
        response: Response = html_error(request, problem.status, problem.title, detail)
    except Exception:
        _LOG.exception("error_page_failed")
        return None
    return response


def install(app: FastAPI) -> None:
    """Register the handlers. Unexpected errors are left to `UnexpectedErrors`."""

    @app.exception_handler(ProblemError)
    async def _problem(request: Request, error: ProblemError) -> Response:
        return problem_response(request, error.problem, detail=error.detail)

    @app.exception_handler(InvalidQuestionError)
    async def _question(request: Request, error: InvalidQuestionError) -> Response:
        return _invalid_field(request, "question", str(error))

    @app.exception_handler(UnknownTopicError)
    async def _topic(request: Request, error: UnknownTopicError) -> Response:
        return _invalid_field(request, "topic", str(error))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, error: RequestValidationError) -> Response:
        errors = [
            {
                "field": _field(item["loc"]),
                "message": _FIELD_MESSAGES.get(item["type"], "ungültig"),
            }
            for item in error.errors()
        ]
        summary = ", ".join(f"{item['field']} ({item['message']})" for item in errors)
        return problem_response(
            request, VALIDATION_ERROR, detail=f"Ungültige Angaben: {summary}.", errors=errors
        )

    @app.exception_handler(HTTPException)
    async def _http(request: Request, error: HTTPException) -> Response:
        problem = _BY_STATUS.get(error.status_code) or ProblemType(
            "request_failed",
            error.status_code,
            "Anfrage nicht möglich",
            "Die Anfrage konnte nicht verarbeitet werden.",
        )
        # The framework speaks English. A text of our own pages is kept.
        own = error.status_code != 400 and error.detail != HTTPStatus(error.status_code).phrase
        return problem_response(
            request, problem, detail=error.detail if own else None, headers=error.headers
        )

    # The adapters let the errors of SQLAlchemy pass, and `console` recognises them the same
    # way. The import rules keep the shells away from the adapters, not from the library.
    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    @app.exception_handler(PoolTimeoutError)
    async def _database(request: Request, error: Exception) -> Response:
        _LOG.error("database_unavailable", exc_info=error)
        return problem_response(request, SERVICE_UNAVAILABLE)


def _invalid_field(request: Request, field: str, message: str) -> Response:
    errors = [{"field": field, "message": message}]
    return problem_response(request, VALIDATION_ERROR, detail=message, errors=errors)


def _field(location: Sequence[int | str]) -> str:
    """`("body", "question")` is `question`; a broken body as a whole is `body`."""
    names = [part for part in location if isinstance(part, str)]
    return ".".join(names[1:] or names)


class UnexpectedErrors:
    """Answers with 500 inside the other middleware, so that their headers are not lost.

    The framework would do it outside of them and raise the error again for the server log,
    whose text may contain the question.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def watched_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self._app(scope, receive, watched_send)
        except Exception:
            _LOG.exception("unexpected_error")
            if started:
                raise
            await problem_response(Request(scope), INTERNAL_ERROR)(scope, receive, send)
