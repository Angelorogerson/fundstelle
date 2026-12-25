"""T-S-07: what the process writes holds no question, no key and no password.

Unlike `test_requests`, the adapters are real here, and with them the errors they raise.
"""

import logging
from collections.abc import Callable, Iterator
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from fundstelle import bootstrap
from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.api.app import create_app
from fundstelle.config import Settings
from fundstelle.web.routes import install
from tests.api.standins import services
from tests.corpus import ROOT
from tests.unit.test_ask import Catalog, Setup
from tests.unit.test_llm_ollama import SteppingClock
from tests.unit.test_llm_openai_compat import RESPONSE

WORD = "Zauberkunde"
QUESTION = f"Wie oft darf ich die Prüfung in {WORD} wiederholen?"
KEY = "not-a-real-key"
SECRET = "not-a-real-secret"
PASSWORD = "not-a-real-password"
ACCOUNT = "not-a-real-account"
ADDRESS = "203.0.113.9"
PRIVATE = (WORD, KEY, SECRET, PASSWORD, ACCOUNT, ADDRESS)
HEADERS = {"CF-Connecting-IP": ADDRESS}


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.chdir(ROOT)
    return Settings(
        _env_file=None,
        env="staging",  # public like production, which also refuses draft legal texts
        database_url=f"postgresql+psycopg://user:{PASSWORD}@127.0.0.1:1/none",
        embedding_backend="fake",
        llm_mode="openai_compat",
        llm_api_base=f"https://llm.test/{ACCOUNT}/v1",
        llm_api_model="test-model",
        llm_api_key=KEY,
        rate_limit_secret=SECRET,
        rate_limit_per_min=1000,
        log_level="debug",
    )


@pytest.fixture
def written(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> Iterator[Callable[[], str]]:
    """Everything on stdout and stderr, and all records of all loggers with their tracebacks.

    An error tracker sees such records, even though `JsonFormatter` leaves the texts out.
    """
    # Only the client of these tests uses this library. The application uses `httpx`.
    caplog.set_level(logging.WARNING, logger="httpx2")
    # Last, because each call also sets the level of what is kept.
    caplog.set_level(logging.DEBUG)
    yield lambda: "\n".join((*capfd.readouterr(), caplog.text))


def assert_private(output: str) -> None:
    assert '"event": "request"' in output, "nothing on stdout"
    assert "INFO     fundstelle.api.request_context" in output, "records are not kept"
    assert [private for private in PRIVATE if private in output] == []


class Usage:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def try_consume(self, day: date, provider: str, limit: int) -> bool:
        if self.error:
            raise self.error
        return True


def provider(outcome: httpx.Response | type[httpx.RequestError]) -> httpx.MockTransport:
    """A provider that repeats what it was sent, as some error pages do."""

    def handle(request: httpx.Request) -> httpx.Response:
        sent = f"{request.url} {request.headers['Authorization']} {request.content.decode()}"
        assert KEY in sent and WORD in sent
        if isinstance(outcome, httpx.Response):
            outcome.headers["X-Echo"] = KEY
            return outcome
        raise outcome(sent, request=request)

    return httpx.MockTransport(handle)


OUTCOMES = {
    "answer": httpx.Response(200, json=RESPONSE),
    "wrong key": httpx.Response(401, text=f"{KEY} {QUESTION}"),
    "no quota": httpx.Response(429, text=f"{KEY} {QUESTION}"),
    "failure": httpx.Response(500, text=f"{KEY} {QUESTION}"),
    "redirect": httpx.Response(307, headers={"Location": f"http://evil.test/{KEY}"}),
    "no json": httpx.Response(200, text=f"{KEY} {QUESTION}"),
    "other json": httpx.Response(200, json={"error": f"{KEY} {QUESTION}"}),
    "invalid output": httpx.Response(
        200, json={"choices": [{"message": {"content": f"{KEY} {QUESTION}"}}]}
    ),
    "timeout": httpx.ReadTimeout,
    "refused": httpx.ConnectError,
    "illegal header": httpx.LocalProtocolError,
}


@pytest.mark.parametrize("outcome", OUTCOMES.values(), ids=OUTCOMES)
def test_model(
    settings: Settings,
    written: Callable[[], str],
    outcome: httpx.Response | type[httpx.RequestError],
) -> None:
    model = OpenAiCompatibleLanguageModel(
        settings.llm_api_base,
        settings.llm_api_model,
        SecretStr(KEY),
        timeout_s=60,
        daily_limit=150,
        usage=Usage(),
        clock=SteppingClock(),
        transport=provider(outcome),
    )
    setup = Setup(model=model)
    client = client_with(settings, setup)
    for response in (
        client.post("/api/v1/ask", json={"question": QUESTION}, headers=HEADERS),
        client.post("/ask", data={"question": QUESTION}, headers=HEADERS),
    ):
        assert response.status_code == 200
        assert KEY not in response.text
    assert len(setup.log.entries) == 2
    assert WORD not in str(setup.log.entries)
    assert_private(written())


def test_quota_counter_without_a_database(settings: Settings, written: Callable[[], str]) -> None:
    """The other failures of the database are below, with the real error."""
    error = OperationalError("INSERT", {}, ConnectionRefusedError())
    model = OpenAiCompatibleLanguageModel(
        settings.llm_api_base,
        settings.llm_api_model,
        SecretStr(KEY),
        timeout_s=60,
        daily_limit=150,
        usage=Usage(error),
        clock=SteppingClock(),
        transport=httpx.MockTransport(lambda request: httpx.Response(200)),
    )
    client = client_with(settings, Setup(model=model))
    response = client.post("/api/v1/ask", json={"question": QUESTION}, headers=HEADERS)
    assert response.status_code == 503
    assert_private(written())


def test_database(settings: Settings, written: Callable[[], str]) -> None:
    """The whole application as it is started, with a database that refuses connections."""
    bootstrap._shared_engine.cache_clear()
    try:
        client = TestClient(bootstrap.build_app(settings))
        responses = [
            client.post("/ask", data={"question": QUESTION}, headers=HEADERS),
            client.get("/api/v1/search", params={"q": QUESTION}, headers=HEADERS),
        ]
    finally:
        bootstrap._shared_engine.cache_clear()
    for response in responses:
        assert response.status_code == 503
        assert not [private for private in PRIVATE if private in response.text]
    output = written()
    assert "OperationalError" in output
    assert_private(output)


def test_settings_do_not_show_their_secrets(settings: Settings) -> None:
    """Whoever logs the settings by mistake still writes no key."""
    shown = f"{settings!r} {settings} {settings.model_dump()} {settings.model_dump_json()}"
    assert not [secret for secret in (KEY, SECRET, PASSWORD) if secret in shown]


def client_with(settings: Settings, setup: Setup) -> TestClient:
    app = create_app(services(settings=settings, ask=setup.service, catalog=Catalog()))
    install(app)
    return TestClient(app)
