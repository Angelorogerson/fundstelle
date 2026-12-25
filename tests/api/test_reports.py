"""T-A-16: POST /api/v1/reports."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from tests.api.standins import FakeReports

URL = "/api/v1/reports"
REPORT = {"request_id": "c0ffee12", "reason": "wrong"}


@pytest.fixture
def reports() -> FakeReports:
    return FakeReports("c0ffee12")


@pytest.fixture
def client(make_client: Callable[..., TestClient], reports: FakeReports) -> TestClient:
    return make_client(reports=reports)


@pytest.mark.parametrize("reason", ["wrong", "outdated", "unclear", "other"])
def test_known_answer(client: TestClient, reports: FakeReports, reason: str) -> None:
    response = client.post(URL, json=REPORT | {"reason": reason})
    assert response.status_code == 202
    assert response.content == b""
    assert "content-type" not in response.headers
    assert [(r.request_id, r.reason) for r in reports.stored] == [("c0ffee12", reason)]


def test_same_report_twice(client: TestClient, reports: FakeReports) -> None:
    assert [client.post(URL, json=REPORT).status_code for _ in range(2)] == [202, 202]
    assert len(reports.stored) == 1


@pytest.mark.parametrize("request_id", ["unknown-id", "x", "", "ü" * 100])
def test_unknown_answer(client: TestClient, reports: FakeReports, request_id: str) -> None:
    response = client.post(URL, json=REPORT | {"request_id": request_id})
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["type"].endswith("/problems/answer_not_found")
    assert reports.stored == []


@pytest.mark.parametrize(
    ("change", "field", "message"),
    [
        ({"comment": "Ich bin krank"}, "comment", "ungültig"),
        ({"question": "Darf ich das?"}, "question", "ungültig"),
        ({"reason": "Ich bin krank"}, "reason", "unbekannter Wert"),
        ({"reason": None}, "reason", "unbekannter Wert"),
        ({"request_id": "a\0b"}, "request_id", "enthält unzulässige Zeichen"),
        ({"request_id": 7}, "request_id", "kein Text"),
    ],
)
def test_anything_else_is_refused(
    client: TestClient, reports: FakeReports, change: dict[str, object], field: str, message: str
) -> None:
    response = client.post(URL, json=REPORT | change)
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": field, "message": message}]
    assert "krank" not in response.text
    assert reports.stored == []


def test_both_fields_are_required(client: TestClient) -> None:
    for field in REPORT:
        body = {name: value for name, value in REPORT.items() if name != field}
        response = client.post(URL, json=body)
        assert response.status_code == 422
        assert response.json()["errors"] == [{"field": field, "message": "fehlt"}]


def test_only_json(client: TestClient) -> None:
    assert client.post(URL, data=REPORT).status_code == 415


def test_database_is_down(make_client: Callable[..., TestClient]) -> None:
    error = OperationalError("INSERT", None, Exception("down"))
    response = make_client(reports=FakeReports(error=error)).post(URL, json=REPORT)
    assert response.status_code == 503
