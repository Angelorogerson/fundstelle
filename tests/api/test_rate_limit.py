"""T-A-06: rate limit per client (US-14)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fundstelle.api.app import create_app
from fundstelle.api.rate_limit import MemoryRateCounter, pseudonym
from fundstelle.config import Settings
from tests.api.standins import QUESTION, services

ASK = "/api/v1/ask"
START = datetime(2027, 1, 15, 12, 0, 20, tzinfo=UTC)


class Watch:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class SpyCounter(MemoryRateCounter):
    def __init__(self) -> None:
        super().__init__()
        self.clients: list[str] = []

    def hit(self, client: str, window_start: datetime) -> int:
        self.clients.append(client)
        return super().hit(client, window_start)


@pytest.fixture
def watch() -> Watch:
    return Watch()


@pytest.fixture
def counter() -> SpyCounter:
    return SpyCounter()


def make_app(watch: Watch, counter: SpyCounter, env: str = "local") -> FastAPI:
    settings = Settings(_env_file=None, env=env, llm_mode="fake", rate_limit_secret="s")
    return create_app(services(settings=settings), rate_counter=counter, now=watch)


def ask(client: TestClient, **headers: str) -> int:
    return client.post(ASK, json={"question": QUESTION}, headers=headers).status_code


def test_eleventh_request_in_a_minute(watch: Watch, counter: SpyCounter) -> None:
    client = TestClient(make_app(watch, counter))
    assert [ask(client) for _ in range(10)] == [200] * 10
    response = client.post(ASK, json={"question": QUESTION})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "40"
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"].endswith("Bitte warte 40 Sekunden.")
    watch.now = START + timedelta(seconds=39)
    response = client.post(ASK, json={"question": QUESTION})
    assert response.headers["retry-after"] == "1"
    assert response.json()["detail"].endswith("Bitte warte 1 Sekunde.")
    watch.now = START + timedelta(seconds=40)
    assert ask(client) == 200


def test_searching_and_asking_share_the_limit(watch: Watch, counter: SpyCounter) -> None:
    client = TestClient(make_app(watch, counter))
    for _ in range(2):
        assert ask(client) == 200
        assert client.get("/api/v1/search", params={"q": "Frist"}).status_code == 200
        assert client.post("/api/v1/reports").status_code == 415
        # The pages are built by another package, but already counted.
        assert client.post("/ask").status_code == 404
        assert client.get("/search").status_code == 404
    assert client.get("/search").status_code == 429
    assert ask(client) == 429
    for path in ("/health", "/ready", "/api/v1/topics", "/api/v1/documents"):
        assert client.get(path).status_code == 200


def test_reports_share_the_limit(watch: Watch, counter: SpyCounter) -> None:
    client = TestClient(make_app(watch, counter))
    report = {"request_id": "c0ffee12", "reason": "wrong"}
    for _ in range(5):
        assert client.post("/api/v1/reports", json=report).status_code == 202
        assert client.post("/reports").status_code == 404
    assert client.post("/api/v1/reports", json=report).status_code == 429
    assert client.post("/reports").status_code == 429


def test_page_for_people_keeps_retry_after(watch: Watch, counter: SpyCounter) -> None:
    from fastapi.responses import HTMLResponse

    app = make_app(watch, counter)
    app.state.html_error = lambda request, status, title, detail: HTMLResponse(detail, status)
    client = TestClient(app)
    responses = [client.get("/search") for _ in range(11)]
    assert responses[-1].status_code == 429
    assert responses[-1].headers["retry-after"] == "40"
    assert responses[-1].text == "Zu viele Fragen in kurzer Zeit. Bitte warte 40 Sekunden."


@pytest.mark.parametrize("env", ["local", "ci"])
def test_forwarded_address_is_ignored_without_a_proxy(
    watch: Watch, counter: SpyCounter, env: str
) -> None:
    client = TestClient(make_app(watch, counter, env))
    for number in range(3):
        address = f"203.0.113.{number}"
        ask(client, **{"X-Forwarded-For": address, "CF-Connecting-IP": address})
    assert len(set(counter.clients)) == 1


@pytest.mark.parametrize("env", ["staging", "production"])
def test_forwarded_address_counts_behind_the_proxy(
    watch: Watch, counter: SpyCounter, env: str
) -> None:
    client = TestClient(make_app(watch, counter, env))
    ask(client, **{"X-Forwarded-For": "203.0.113.1, 10.0.0.1"})
    ask(client, **{"X-Forwarded-For": "203.0.113.2, 10.0.0.1"})
    # What the client claims itself does not matter if Cloudflare names it.
    ask(client, **{"X-Forwarded-For": "198.51.100.7", "CF-Connecting-IP": "203.0.113.1"})
    ask(client)
    first, second, third, direct = counter.clients
    assert first == third
    assert len({first, second, direct}) == 3


def test_counter_never_sees_an_address(watch: Watch, counter: SpyCounter) -> None:
    client = TestClient(make_app(watch, counter, "production"))
    ask(client, **{"X-Forwarded-For": "203.0.113.1"})
    watch.now = START + timedelta(days=1)
    ask(client, **{"X-Forwarded-For": "203.0.113.1"})
    today, tomorrow = counter.clients
    assert today == pseudonym("203.0.113.1", date(2027, 1, 15), b"s")
    assert today != tomorrow
    assert "203.0.113.1" not in today
    assert pseudonym("203.0.113.1", date(2027, 1, 15), b"other") != today


def test_counter_forgets_the_last_window() -> None:
    counter = MemoryRateCounter()
    assert [counter.hit("a", START), counter.hit("a", START), counter.hit("b", START)] == [1, 2, 1]
    assert counter.hit("b", START + timedelta(minutes=1)) == 1
    assert counter.hit("a", START + timedelta(minutes=1)) == 1
