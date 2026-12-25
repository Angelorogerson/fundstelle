"""T-A-13, T-S-06 and T-S-07: request ids, security headers and log lines."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from time import sleep

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from fundstelle.api.app import create_app
from fundstelle.api.logs import JsonFormatter
from fundstelle.config import Settings
from fundstelle.domain.answer import Answer
from tests.api.standins import ANSWERED, QUESTION, FakeAsk, FakeSearch, services

ASK = "/api/v1/ask"
PATHS = ["/health", "/openapi.json", "/api/v1/topics", "/nothing", ASK]


@pytest.mark.parametrize("path", PATHS)
def test_own_request_id_is_kept(client: TestClient, path: str) -> None:  # T-A-13
    response = client.get(path, headers={"X-Request-ID": "my-request_1"})
    assert response.headers["x-request-id"] == "my-request_1"


@pytest.mark.parametrize(
    "given", ["", "short", "x" * 65, "with space 12", "12345678;drop", "üüüüüüüü"]
)
def test_invalid_request_id_is_replaced(client: TestClient, given: str) -> None:  # T-A-13
    headers = {b"X-Request-ID": given.encode()}
    ids = [client.get("/health", headers=headers).headers["x-request-id"] for _ in range(2)]
    assert given not in ids
    assert len(set(ids)) == 2
    assert all(len(request_id) == 32 for request_id in ids)


def test_service_gets_the_request_id(make_client: Callable[..., TestClient]) -> None:
    ask = FakeAsk()
    response = make_client(ask=ask).post(ASK, json={"question": QUESTION})
    assert ask.calls == [(QUESTION, None, response.headers["x-request-id"])]


@pytest.mark.parametrize("path", PATHS)
def test_security_headers(client: TestClient, path: str) -> None:  # T-S-06
    headers = client.get(path).headers
    assert headers["content-security-policy"] == (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert "strict-transport-security" not in headers


def test_unexpected_error_keeps_all_headers(make_client: Callable[..., TestClient]) -> None:
    response = make_client(ask=FakeAsk(RuntimeError())).post(ASK, json={"question": QUESTION})
    assert response.status_code == 500
    assert response.headers["x-request-id"] == response.json()["request_id"]
    assert "content-security-policy" in response.headers


@pytest.mark.parametrize("env", ["staging", "production"])
def test_https_only_in_public(make_client: Callable[..., TestClient], env: str) -> None:
    settings = Settings(_env_file=None, env=env, llm_mode="fake", rate_limit_secret="s")
    headers = make_client(settings=settings).get("/health").headers
    assert headers["strict-transport-security"] == "max-age=31536000"


def test_no_interactive_docs(client: TestClient) -> None:
    """Swagger UI would need scripts that the content security policy forbids."""
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404


def lines(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_one_line_per_request(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    client.post(ASK, json={"question": QUESTION}, headers={"X-Request-ID": "c0ffee12"})
    client.get("/nothing")
    first, second = lines(capsys)
    assert first.pop("time")
    assert isinstance(first.pop("duration_ms"), int)
    assert first == {
        "level": "info",
        "event": "request",
        "request_id": "c0ffee12",
        "method": "POST",
        "path": ASK,
        "status": 200,
        "answer_status": "answered",
        "abstain_reason": None,
        "error_code": None,
        "timings_ms": {"retrieval": 120, "llm": 14800, "total": 14950},
    }
    assert (second["path"], second["status"]) == ("/nothing", 404)


def test_log_holds_no_question_no_address_and_no_key(  # T-S-07
    capfd: pytest.CaptureFixture[str],
) -> None:
    settings = Settings(
        _env_file=None,
        env="production",
        llm_mode="fake",
        rate_limit_secret="very-secret",
        log_level="debug",
        rate_limit_per_min=3,
    )
    failure = OperationalError("SELECT :q", {"q": QUESTION}, Exception(QUESTION))
    headers = {"X-Forwarded-For": "203.0.113.9"}
    for ask, search in (
        (FakeAsk(), FakeSearch()),
        (FakeAsk(RuntimeError(QUESTION)), FakeSearch(failure)),
    ):
        parts = services(settings=settings, ask=ask, search=search)
        client = TestClient(create_app(parts, now=lambda: datetime(2027, 1, 15, tzinfo=UTC)))
        for _ in range(2):
            client.post(ASK, json={"question": QUESTION}, headers=headers)
            client.get("/api/v1/search", params={"q": QUESTION}, headers=headers)
    captured = capfd.readouterr()
    assert captured.err == ""
    entries = [json.loads(line) for line in captured.out.splitlines()]
    statuses = [entry["status"] for entry in entries if entry["event"] == "request"]
    assert statuses == [200, 200, 200, 429, 500, 503, 500, 429]
    searches = [entry for entry in entries if entry.get("path") == "/api/v1/search"]
    assert len(searches) == 4
    for private in ("wiederholen", "203.0.113.9", "testclient", "very-secret"):
        assert private not in captured.out


def test_error_line_names_kind_and_place(
    make_client: Callable[..., TestClient], capsys: pytest.CaptureFixture[str]
) -> None:
    failure = OperationalError("SELECT 1", {}, Exception())
    failure.__cause__ = ConnectionRefusedError()
    make_client(search=FakeSearch(failure)).get("/api/v1/search", params={"q": "Frist"})
    error, request = lines(capsys)
    assert (error["level"], error["event"]) == ("error", "database_unavailable")
    assert error["error"] == ["OperationalError", "ConnectionRefusedError"]
    assert error["at"][-1].startswith("standins.py:")
    assert error["request_id"] == request["request_id"]


def test_access_log_of_the_server_is_off(make_app: Callable[..., FastAPI]) -> None:
    """uvicorn writes these lines only if the logger has a handler."""
    access = logging.getLogger("uvicorn.access")
    access.addHandler(logging.StreamHandler())
    make_app()
    assert not access.hasHandlers()


@pytest.mark.parametrize("name", ["httpx", "httpcore"])
def test_address_of_the_model_provider_is_not_logged(
    make_app: Callable[..., FastAPI], monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    logger = logging.getLogger(name)
    monkeypatch.setattr(logger, "level", logging.INFO)
    make_app()
    assert not logger.isEnabledFor(logging.INFO)
    assert logger.isEnabledFor(logging.WARNING)


class SlowAsk(FakeAsk):
    def ask(self, question: str, **options: str | None) -> Answer:
        sleep(0.1)
        super().ask(question, **options)
        return ANSWERED


def test_twenty_requests_at_once(make_app: Callable[..., FastAPI]) -> None:
    """Load test of AP-5.2: requests run side by side and keep their ids."""
    ask = SlowAsk()
    transport = httpx.ASGITransport(app=make_app(ask=ask))
    ids = [f"request-{number}" for number in range(20)]

    async def run() -> list[httpx.Response]:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await asyncio.gather(
                *(
                    client.post(ASK, json={"question": QUESTION}, headers={"X-Request-ID": name})
                    for name in ids
                )
            )

    responses = asyncio.run(run())
    assert [response.status_code for response in responses] == [200] * 20
    assert [response.headers["x-request-id"] for response in responses] == ids
    assert sorted(call[2] for call in ask.calls) == sorted(ids)


def test_failing_log_line_does_not_print_the_exception(
    make_client: Callable[..., TestClient],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # T-S-07
    def fail(self: object, record: object) -> str:
        raise TypeError("cannot be written")

    client = make_client()
    monkeypatch.setattr(JsonFormatter, "format", fail)
    try:
        raise ValueError("Bekomme ich wegen meiner Krankheit mehr Zeit?")
    except ValueError:
        logging.getLogger("fundstelle").exception("failed")
    printed = capsys.readouterr()
    assert "Krankheit" not in printed.out + printed.err
    assert "log_line_failed" in printed.err
    assert client.get("/health").status_code == 200
