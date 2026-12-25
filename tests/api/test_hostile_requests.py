"""T-S-04 and other hostile requests to the JSON API: refused at once, never an error."""

import gzip
import json
from collections.abc import Callable
from time import perf_counter
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.api.standins import QUESTION, FakeAsk, FakeSearch

ASK = "/api/v1/ask"
SEARCH = "/api/v1/search"
JSON = {"Content-Type": "application/json"}


def answered_quickly(client: TestClient, method: str, path: str, **options: Any) -> httpx.Response:
    """The second try counts if the computer was busy during the first."""
    for _ in range(2):
        started = perf_counter()
        response = client.request(method, path, **options)
        if perf_counter() - started < 1:
            return response
    raise AssertionError("slower than one second")


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (json.dumps({"question": "x" * 501}).encode(), 422),
        (json.dumps({"question": "x" * 60_000}).encode(), 422),
        (json.dumps({"question": "x" * 70_000}).encode(), 413),
        (json.dumps({"question": QUESTION + "\0"}).encode(), 422),
        (json.dumps({"question": QUESTION, "topic": "\0"}).encode(), 422),
        (json.dumps({"question": QUESTION, "topic": "x" * 60_000}).encode(), 422),
        (rb'{"question": "Wie oft bitte \ud800"}', 422),
        (bytes(range(256)) * 200, 422),
        (b'{"question": "\xff\xfe\xfd Wie oft bitte"}', 422),
        (b'{"question": ' + b"9" * 60_000 + b"}", 422),
        (b'{"question": ' + b"[" * 30_000 + b"]" * 30_000 + b"}", 422),
        (b'{"question": NaN}', 422),
        (b"", 422),
    ],
    ids=lambda value: None if isinstance(value, bytes) else str(value),
)
def test_hostile_body(client: TestClient, body: bytes, status: int) -> None:  # T-S-04
    response = answered_quickly(client, "POST", ASK, content=body, headers=JSON)
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert "x" * 100 not in response.text


@pytest.mark.parametrize(
    "query",
    [
        "q=" + "x" * 501,
        "q=" + "x" * 60_000,
        "q=Frist%00",
        "q=Frist&limit=" + "9" * 6000,
        "q=Frist&limit=1e9",
        "q=Frist&limit=%D9%A5%00",
        "q=Frist&retriever=" + "x" * 6000,
    ],
)
def test_hostile_query(make_client: Callable[..., TestClient], query: str) -> None:  # T-S-04
    search = FakeSearch()
    response = answered_quickly(make_client(search=search), "GET", f"{SEARCH}?{query}")
    assert response.status_code == 422
    assert search.calls == []


def test_undecodable_query_is_searched_as_text(make_client: Callable[..., TestClient]) -> None:
    search = FakeSearch()
    response = answered_quickly(make_client(search=search), "GET", f"{SEARCH}?q=%ff%fe%80Frist")
    assert response.status_code == 200
    [(query, _)] = search.calls
    assert query == "\ufffd\ufffd\ufffdFrist"


def test_compressed_body_is_not_unpacked(make_client: Callable[..., TestClient]) -> None:
    """Thirty kilobytes could become thirty megabytes."""
    ask = FakeAsk()
    client = make_client(ask=ask)
    headers = JSON | {"Content-Encoding": "gzip"}
    for body in (b"x" * 30_000_000, json.dumps({"question": QUESTION}).encode()):
        packed = gzip.compress(body)
        assert client.post(ASK, content=packed, headers=headers).status_code == 422
    assert ask.calls == []


def test_the_checked_value_is_the_used_one(make_client: Callable[..., TestClient]) -> None:
    """Whoever sends a value twice must not have one checked and the other one used."""
    ask, search = FakeAsk(), FakeSearch()
    client = make_client(ask=ask, search=search)
    long = "x" * 501
    twice = '{"question": "%s", "question": "%s"}'
    assert client.post(ASK, content=twice % (QUESTION, long), headers=JSON).status_code == 422
    assert client.post(ASK, content=twice % (long, QUESTION), headers=JSON).status_code == 200
    assert ask.calls[-1][0] == QUESTION
    assert client.get(f"{SEARCH}?q=Frist&q={long}").status_code == 422
    assert client.get(f"{SEARCH}?q={long}&q=Frist").status_code == 200
    assert [query for query, _ in search.calls] == ["Frist"]


@pytest.mark.parametrize("line_break", ["\r\n", "\n", "\r", "%0d%0a", "\u2028"])
def test_no_header_through_the_request_id(client: TestClient, line_break: str) -> None:
    """The server refuses line breaks as well, but the application must not rely on it."""
    given = f"12345678{line_break}Set-Cookie: a=b"
    response = client.get("/health", headers={b"X-Request-ID": given.encode()})
    assert "set-cookie" not in response.headers
    assert len(response.headers["x-request-id"]) == 32


def test_a_reused_request_id_changes_nothing(make_client: Callable[..., TestClient]) -> None:
    """The id is chosen by the client, so nothing may depend on it being unique."""
    ask = FakeAsk()
    client = make_client(ask=ask)
    headers = {"X-Request-ID": "c0ffee12"}
    for _ in range(2):
        assert client.post(ASK, json={"question": QUESTION}, headers=headers).status_code == 200
    assert len(ask.calls) == 2
