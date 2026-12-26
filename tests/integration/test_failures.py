"""Failures of the model provider and of the database, through the whole application (AP-7.16).

The provider is a small HTTP server in this process, the database is the real one. The workflow
`load.yml` additionally stops the container of the database while people are asking.
"""

import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Semaphore, Thread
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from fundstelle import bootstrap
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.vector import SqlEmbeddingRepository
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.domain.answer import ErrorCode
from fundstelle.services.index import IndexService
from fundstelle.web.views import ERROR_TEXTS
from tests.corpus import ROOT
from tests.integration.test_ingest import REQUEST, service

ASK = "/api/v1/ask"
QUESTION = "Was steht in § 3a zum Quarzlabor?"
KEY = "test-key-7c1f"
HTMX = {"HX-Request": "true"}

type Response = tuple[int, bytes]
type Start = Callable[..., TestClient]


def completion(content: str) -> Response:
    return 200, json.dumps({"choices": [{"message": {"content": content}}]}).encode()


def answered() -> Response:
    statement = {"text": "Ein Freiversuch ist möglich.", "kind": "answer", "citations": [1]}
    return completion(json.dumps({"status": "answered", "statements": [statement]}))


class Provider:
    """An OpenAI-compatible service. The test chooses how it responds."""

    def __init__(self) -> None:
        self.url = ""
        self.respond: Callable[[], Response] = answered
        self.calls = Semaphore(0)
        self.released = Event()

    def hang(self) -> Response:
        self.released.wait(30)
        return answered()

    def wait_for_calls(self, count: int) -> None:
        for _ in range(count):
            assert self.calls.acquire(timeout=20)

    def was_called(self) -> bool:
        return self.calls.acquire(blocking=False)


@pytest.fixture
def provider() -> Iterator[Provider]:
    found = Provider()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            found.calls.release()
            status, content = found.respond()
            self.send_response(status)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_: Any) -> None:
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size = 50

        def handle_error(self, *_: Any) -> None:
            """The application gave up waiting."""

    server = Server(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    found.url = f"http://127.0.0.1:{server.server_port}"
    yield found
    found.released.set()
    server.shutdown()
    server.server_close()


@pytest.fixture
def start(engine: Engine, provider: Provider, monkeypatch: pytest.MonkeyPatch) -> Start:
    """Start the application as `serve` does, with changed settings if needed."""
    service(SqlDocumentRepository(engine)).ingest(REQUEST)
    IndexService(FakeEmbedder(), SqlEmbeddingRepository(engine)).index()
    monkeypatch.chdir(ROOT)

    def make(**changes: str) -> TestClient:
        settings = {
            "ENV": "ci",
            "EMBEDDING_BACKEND": "fake",
            "LLM_MODE": "openai_compat",
            "LLM_API_BASE": provider.url,
            "LLM_API_MODEL": "test-model",
            "LLM_API_KEY": KEY,
            "RATE_LIMIT_PER_MIN": "1000",
        }
        for name, value in (settings | changes).items():
            monkeypatch.setenv(f"FUNDSTELLE_{name}", value)
        return TestClient(bootstrap.build_app())

    return make


def ask(client: TestClient) -> dict[str, Any]:
    response = client.post(ASK, json={"question": QUESTION})
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def assert_everything_else_works(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert client.get("/").status_code == 200
    found = client.get("/search", params={"q": "Freiversuch"})
    assert found.status_code == 200
    assert "/sections/spo-2024:" in found.text


def assert_no_content(log: str) -> None:
    lines = [json.loads(line) for line in log.splitlines()]
    assert lines
    for secret in ("quarzlabor", KEY, "freiversuch", "provider details"):
        assert secret not in json.dumps(lines, ensure_ascii=False).lower()


def assert_error_with_hits(client: TestClient, code: ErrorCode) -> None:
    body = ask(client)
    assert (body["answer_status"], body["error_code"]) == ("error", code)
    assert body["statements"] == []
    assert body["retrieval"]["hits"][0]["section_id"] == "spo-2024:§3a"
    page = client.post("/ask", data={"question": QUESTION}, headers=HTMX)
    assert page.status_code == 200
    assert ERROR_TEXTS[code] in page.text
    assert "/sections/spo-2024:" in page.text


@pytest.mark.parametrize(
    ("status", "content", "code"),
    [
        (500, b"provider details", ErrorCode.MODEL_UNAVAILABLE),
        (200, b"<html>provider details</html>", ErrorCode.MODEL_UNAVAILABLE),
        (200, b"{}", ErrorCode.MODEL_UNAVAILABLE),
        (429, b"{}", ErrorCode.QUOTA_EXHAUSTED),
        (*completion("Das ist kein JSON."), ErrorCode.INVALID_MODEL_OUTPUT),
        (*completion('{"status": "answered", "statements"'), ErrorCode.INVALID_MODEL_OUTPUT),
    ],
)
def test_model_is_broken(
    start: Start,
    provider: Provider,
    capsys: pytest.CaptureFixture[str],
    status: int,
    content: bytes,
    code: ErrorCode,
) -> None:
    client = start()
    provider.respond = lambda: (status, content)
    assert_error_with_hits(client, code)
    assert_everything_else_works(client)
    assert_no_content(capsys.readouterr().out)
    provider.respond = answered
    assert ask(client)["answer_status"] == "answered"


def test_model_is_down(start: Start, capsys: pytest.CaptureFixture[str]) -> None:
    client = start(LLM_API_BASE="http://127.0.0.1:1")
    assert_error_with_hits(client, ErrorCode.MODEL_UNAVAILABLE)
    assert_everything_else_works(client)
    assert_no_content(capsys.readouterr().out)


def test_model_is_too_slow(
    start: Start, provider: Provider, capsys: pytest.CaptureFixture[str]
) -> None:
    client = start(LLM_TIMEOUT_S="0.5")
    provider.respond = provider.hang
    assert_error_with_hits(client, ErrorCode.MODEL_TIMEOUT)
    assert_everything_else_works(client)
    assert_no_content(capsys.readouterr().out)


def test_twenty_waiting_people_do_not_block_the_others(start: Start, provider: Provider) -> None:
    provider.respond = provider.hang
    # One event loop and one pool of threads for all requests, as in the server.
    with start(LLM_TIMEOUT_S="30") as client, ThreadPoolExecutor(20) as pool:
        waiting = [pool.submit(ask, client) for _ in range(20)]
        try:
            provider.wait_for_calls(20)
            assert_everything_else_works(client)
            assert not any(answer.done() for answer in waiting)
        finally:
            provider.released.set()
        assert {answer.result()["answer_status"] for answer in waiting} == {"answered"}


def test_daily_quota_is_empty(
    start: Start, provider: Provider, capsys: pytest.CaptureFixture[str]
) -> None:
    client = start(LLM_DAILY_LIMIT="1")
    assert ask(client)["answer_status"] == "answered"
    assert provider.was_called()
    assert_error_with_hits(client, ErrorCode.QUOTA_EXHAUSTED)
    assert not provider.was_called()
    assert_everything_else_works(client)
    assert_no_content(capsys.readouterr().out)


@pytest.fixture
def refuse(engine: Engine) -> Iterator[Callable[[bool], None]]:
    """Let the server drop and refuse all connections to the database of the test."""
    name = engine.url.database
    server = create_engine(engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT")

    def switch(refused: bool) -> None:
        allowed = "false" if refused else "true"
        with server.connect() as connection:
            connection.execute(text(f'ALTER DATABASE "{name}" WITH ALLOW_CONNECTIONS {allowed}'))
            if refused:
                connection.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                        " WHERE datname = :name"
                    ),
                    {"name": name},
                )

    yield switch
    switch(False)
    server.dispose()


def assert_database_is_missed(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    json_answers = [
        client.get("/ready"),
        client.post(ASK, json={"question": QUESTION}),
        client.get("/api/v1/search", params={"q": QUESTION}),
    ]
    for response in json_answers:
        assert response.status_code == 503
        assert response.headers["content-type"] == "application/problem+json"
        assert response.json()["title"] == "Dienst nicht verfügbar"
    pages = [
        client.get("/"),
        client.get("/search", params={"q": QUESTION}),
        client.post("/ask", data={"question": QUESTION}, headers=HTMX),
        client.get("/sections/spo-2024:§3a"),
    ]
    for page in pages:
        assert page.status_code == 503
        assert "Der Dienst ist gerade gestört." in page.text


def test_database_stops_and_comes_back(
    start: Start, refuse: Callable[[bool], None], capsys: pytest.CaptureFixture[str]
) -> None:
    client = start()
    assert ask(client)["answer_status"] == "answered"
    refuse(True)
    assert_database_is_missed(client)
    log = capsys.readouterr().out
    assert "database_unavailable" in log
    assert_no_content(log)
    refuse(False)
    assert_everything_else_works(client)
    assert ask(client)["answer_status"] == "answered"


def test_database_is_missing_at_the_start(start: Start, refuse: Callable[[bool], None]) -> None:
    refuse(True)
    client = start()
    assert_database_is_missed(client)
    refuse(False)
    assert_everything_else_works(client)
    assert ask(client)["answer_status"] == "answered"
