"""T-S-11: a report to Sentry names the error and its place, never what was asked by whom.

The tests use the application as `build_app` wires it. Only the last step is replaced: the
transport of the SDK, which would send the reports.
"""

import json
import logging
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport
from sqlalchemy.exc import OperationalError, ProgrammingError, SQLAlchemyError
from typer.testing import CliRunner

from fundstelle import __version__, bootstrap, cli
from fundstelle.adapters.db.query_log import SqlQueryLog
from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.adapters.system.clock import SystemClock
from fundstelle.adapters.system.sentry import SentryHandler
from fundstelle.api.rate_limit import MemoryRateCounter
from fundstelle.config import ConfigurationError, Settings
from fundstelle.web import legal
from tests.unit.test_ask import Setup

QUESTION = "Darf ich nach meinem Kreuzbandriss die Klausur nachholen?"
ADDRESS = "203.0.113.77"
KEY = "schluessel-4711"
SECRET = "geheimnis-0815"  # gitleaks:allow, invented
PASSWORD = "kennwort-1234"  # gitleaks:allow, invented
COOKIE = "keks-9876"
DSN = "https://public@o1.ingest.de.sentry.invalid/1"
PRIVATE = ("Kreuzbandriss", ADDRESS, KEY, SECRET, PASSWORD, COOKIE)
QUOTE = f"{QUESTION} {ADDRESS} {KEY} {SECRET} {PASSWORD}"
HEADERS = {
    "X-Forwarded-For": ADDRESS,
    "X-Request-ID": "c0ffee12",
    "Cookie": f"session={COOKIE}",
    "Authorization": f"Bearer {KEY}",
}
ASK = ("POST", "/api/v1/ask", {"json": {"question": QUESTION}})
SEARCH = ("GET", "/api/v1/search", {"params": {"q": QUESTION}})
ASK_PAGE = ("POST", "/ask", {"data": {"question": QUESTION}})
SEARCH_PAGE = ("GET", "/search", {"params": {"q": QUESTION}})


class BrokenEngine:
    """Every use fails with an error that quotes everything it can."""

    def __init__(self, kind: type[SQLAlchemyError]) -> None:
        self.kind = kind

    def connect(self) -> None:
        raise self.kind(f"SELECT '{QUESTION}'", {"q": QUESTION}, Exception(QUOTE))

    begin = connect


class UnlimitedUsage:
    def try_consume(self, day: object, provider: str, limit: int) -> bool:
        return True


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[bytes]]:
    envelopes: list[bytes] = []

    class Outbox(Transport):
        def capture_envelope(self, envelope: Envelope) -> None:
            envelopes.append(envelope.serialize())

    monkeypatch.setattr("sentry_sdk.transport.HttpTransport", Outbox)
    yield envelopes
    logger = logging.getLogger("fundstelle")
    logger.handlers = [h for h in logger.handlers if not isinstance(h, SentryHandler)]


@pytest.fixture(autouse=True)
def approved_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    """The legal texts are drafts until the operator approves them; production needs them."""
    monkeypatch.setattr(legal, "check_legal_pages", lambda settings: None)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        env="production",
        database_url=f"postgresql+psycopg://user:{PASSWORD}@db.invalid/x",
        embedding_backend="fake",
        llm_mode="openai_compat",
        llm_api_base="https://llm.invalid/v1",
        llm_api_model="model",
        llm_api_key=KEY,
        rate_limit_secret=SECRET,
        sentry_dsn=DSN,
    )


@pytest.fixture
def make_app(
    sent: list[bytes], settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., FastAPI]:
    def make(kind: type[SQLAlchemyError] = OperationalError) -> FastAPI:
        monkeypatch.setattr(bootstrap, "_shared_engine", lambda url: BrokenEngine(kind))
        # The counter of the database would fail as well and add a report of its own.
        monkeypatch.setattr(bootstrap, "build_rate_counter", lambda settings: MemoryRateCounter())
        return bootstrap.build_app(settings)

    return make


def request(app: FastAPI, method: str, path: str, options: dict[str, Any]) -> httpx.Response:
    client = TestClient(app, raise_server_exceptions=False, client=(ADDRESS, 50000))
    return client.request(method, path, headers=HEADERS, **options)


def assert_private(*texts: str) -> None:
    for text in texts:
        assert not [word for word in PRIVATE if word in text]


def report_in(sent: list[bytes]) -> dict[str, Any]:
    """The only report that was sent. Its form is checked field by field."""
    [envelope] = sent
    assert_private(envelope.decode())
    header, item, payload = map(json.loads, envelope.splitlines())
    assert set(header) == {"event_id", "sent_at"}
    assert item["type"] == "event"
    assert set(payload) == {
        "event_id",
        "timestamp",
        "platform",
        "level",
        "release",
        "environment",
        "tags",
        "exception",
    }
    assert set(payload["tags"]) <= {"request_id"}
    for error in payload["exception"]["values"]:
        assert set(error) == {"type", "module", "stacktrace"}
        for frame in error["stacktrace"]["frames"]:
            assert set(frame) == {"filename", "module", "function", "lineno", "in_app"}
            assert not {"/", "\\"} & set(f"{frame['filename']}{frame['module']}")
    return payload


def functions(error: dict[str, Any]) -> list[str]:
    return [frame["function"] for frame in error["stacktrace"]["frames"]]


@pytest.mark.parametrize(
    ("asked", "place"),
    [
        (ASK, "SqlLexicalSearch.search"),
        (SEARCH, "SqlLexicalSearch.search"),
        (ASK_PAGE, "SqlLexicalSearch.search"),
        (SEARCH_PAGE, "SqlDocumentRepository.list_documents"),
    ],
)
@pytest.mark.parametrize(
    ("kind", "status"), [(OperationalError, 503), (ProgrammingError, 500)], ids=["down", "defect"]
)
def test_error_of_the_database(
    make_app: Callable[..., FastAPI],
    sent: list[bytes],
    capsys: pytest.CaptureFixture[str],
    asked: tuple[str, str, dict[str, Any]],
    place: str,
    kind: type[SQLAlchemyError],
    status: int,
) -> None:
    assert request(make_app(kind), *asked).status_code == status
    report = report_in(sent)
    assert report["tags"] == {"request_id": "c0ffee12"}
    assert report["release"] == f"fundstelle@{__version__}"
    assert (report["environment"], report["level"]) == ("production", "error")
    [error] = report["exception"]["values"]
    assert (error["type"], error["module"]) == (kind.__name__, "sqlalchemy.exc")
    assert place in functions(error)
    logged = capsys.readouterr()
    assert kind.__name__ in logged.out
    assert_private(logged.out, logged.err)


def model_that_raises(error: Exception) -> OpenAiCompatibleLanguageModel:
    def fail(request: httpx.Request) -> httpx.Response:
        raise error

    return OpenAiCompatibleLanguageModel(
        "https://llm.invalid/v1",
        "model",
        SecretStr(KEY),
        timeout_s=60,
        daily_limit=150,
        usage=UnlimitedUsage(),
        clock=SystemClock(),
        transport=httpx.MockTransport(fail),
    )


def use_model(app: FastAPI, error: Exception) -> None:
    ask = Setup(model=model_that_raises(error)).service
    app.state.services = replace(app.state.services, ask=ask)


def test_error_in_the_model_adapter(
    make_app: Callable[..., FastAPI], sent: list[bytes], capsys: pytest.CaptureFixture[str]
) -> None:
    app = make_app()
    cause = ValueError(QUOTE)
    error = RuntimeError(QUOTE)
    error.__cause__ = cause
    use_model(app, error)
    assert request(app, *ASK).status_code == 500
    first, last = report_in(sent)["exception"]["values"]
    assert (first["type"], last["type"]) == ("ValueError", "RuntimeError")
    assert "OpenAiCompatibleLanguageModel.generate" in functions(last)
    logged = capsys.readouterr()
    assert_private(logged.out, logged.err)


def test_expected_failures_are_not_reported(
    make_app: Callable[..., FastAPI], sent: list[bytes]
) -> None:
    """The weekly overview counts them; a report for each would use up the free quota."""
    app = make_app()
    use_model(app, httpx.ReadTimeout(QUOTE))
    assert request(app, *ASK).json()["error_code"] == "model_timeout"
    assert request(app, "GET", "/nothing", {}).status_code == 404
    assert request(app, "POST", "/api/v1/ask", {"json": {"question": "?"}}).status_code == 422
    assert sent == []


def test_failure_of_the_query_log_is_reported(
    make_app: Callable[..., FastAPI], sent: list[bytes]
) -> None:
    make_app()
    entries = Setup()
    entries.service._query_log = SqlQueryLog(BrokenEngine(OperationalError))
    entries.service._language_model = model_that_raises(httpx.ReadTimeout(QUOTE))
    entries.ask(QUESTION)
    assert "SqlQueryLog.record" in functions(report_in(sent)["exception"]["values"][0])


def test_error_after_the_first_byte_is_reported_once(
    make_app: Callable[..., FastAPI], sent: list[bytes]
) -> None:
    """The error leaves the application in this case, and the server logs it once more."""
    app = make_app()

    @app.get("/half")
    def half() -> StreamingResponse:
        def body() -> Iterator[str]:
            yield "half"
            raise RuntimeError(QUOTE)

        return StreamingResponse(body())

    with pytest.raises(RuntimeError) as caught:
        TestClient(app).get("/half")
    logging.getLogger("uvicorn.error").error("Exception in ASGI", exc_info=caught.value)
    assert report_in(sent)["exception"]["values"][-1]["type"] == "RuntimeError"


def test_whatever_else_an_event_holds_is_dropped(
    make_app: Callable[..., FastAPI], sent: list[bytes]
) -> None:
    make_app()
    [handler] = [
        h for h in logging.getLogger("fundstelle").handlers if isinstance(h, SentryHandler)
    ]
    full = {
        "message": QUESTION,
        "logentry": {"message": QUESTION},
        "request": {"url": f"/search?q={QUESTION}", "headers": HEADERS, "data": QUESTION},
        "user": {"ip_address": ADDRESS},
        "extra": {"question": QUESTION},
        "contexts": {"trace": {"question": QUESTION}},
        "breadcrumbs": {"values": [{"message": QUESTION}]},
        "server_name": ADDRESS,
        "transaction": QUESTION,
        "tags": {"request_id": "c0ffee12", "question": QUESTION},
    }
    handler._client.capture_event(dict(full))
    assert sent == []
    try:
        raise RuntimeError(QUOTE)
    except RuntimeError as error:
        hint = {"exc_info": (RuntimeError, error, error.__traceback__)}
    handler._client.capture_event(dict(full), hint)
    report_in(sent)


def test_a_failing_report_disturbs_nobody(
    make_app: Callable[..., FastAPI],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = make_app()

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError

    monkeypatch.setattr("sentry_sdk.Client.capture_event", fail)
    assert request(app, *ASK).status_code == 503
    logged = capsys.readouterr()
    assert "error_report_failed" in logged.out
    assert_private(logged.out, logged.err)


def test_nothing_is_reported_without_an_address(sent: list[bytes], settings: Settings) -> None:
    bootstrap.build_app(settings.model_copy(update={"sentry_dsn": SecretStr("")}))
    handlers = logging.getLogger("fundstelle").handlers
    assert not [handler for handler in handlers if isinstance(handler, SentryHandler)]


@pytest.mark.parametrize("dsn", ["pasted-by-mistake", "https://o1.ingest.de.sentry.invalid/1"])
def test_wrong_address_stops_the_start(settings: Settings, dsn: str) -> None:
    with pytest.raises(ConfigurationError, match="FUNDSTELLE_SENTRY_DSN") as caught:
        bootstrap.build_app(settings.model_copy(update={"sentry_dsn": SecretStr(dsn)}))
    assert dsn not in str(caught.value)


def test_rehearsal(sent: list[bytes], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNDSTELLE_SENTRY_DSN", DSN)
    result = CliRunner().invoke(cli.app, ["test-alarm"])
    assert result.exit_code == 0, result.output
    [error] = report_in(sent)["exception"]["values"]
    assert error["type"] == "RehearsalError"
    assert functions(error) == ["rehearse_alarm"]


def test_rehearsal_needs_an_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNDSTELLE_SENTRY_DSN", "")
    result = CliRunner().invoke(cli.app, ["test-alarm"])
    assert result.exit_code == 1
    assert "FUNDSTELLE_SENTRY_DSN fehlt" in result.output
