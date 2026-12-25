"""T-A-01 to T-A-05 and T-A-15: POST /api/v1/ask."""

from collections.abc import Callable
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from fundstelle.domain.answer import Timings
from tests.api.standins import ABSTAINED, ANSWERED, ERROR, QUESTION, FakeAsk

URL = "/api/v1/ask"
FIELDS = [
    "answer_status",
    "statements",
    "citations",
    "removed_statements",
    "downgraded_deadlines",
    "topic",
    "notices",
    "contacts",
    "terms",
    "abstain_reason",
    "nearest_sections",
    "error_code",
    "retrieval",
    "timings_ms",
    "model",
    "prompt_version",
    "disclaimer",
]
CONTACT = {
    "key": "exam_office",
    "role": "Prüfungsamt",
    "unit": "Amt",
    "url": "https://example.org",
    "checked_at": "2027-01-15",
}


def test_answered(client: TestClient) -> None:  # T-A-01
    response = client.post(URL, json={"question": QUESTION})
    assert response.status_code == 200
    body = response.json()
    assert list(body) == FIELDS
    assert body["answer_status"] == "answered"
    assert body["statements"][1] == {
        "text": "Das geht innerhalb von zwei Semestern.",
        "kind": "deadline",
        "citation_indexes": [0, 1],
    }
    assert all(statement["citation_indexes"] for statement in body["statements"])
    assert body["citations"][1] == {
        "section_id": "rpo-2026:§23.2~1",
        "document_title": "Rahmenprüfungsordnung",
        "version_label": "Fassung vom 14.07.2026",
        "valid_from": "2026-10-01",
        "label": "§ 23 Abs. 2",
        "url": "/sections/rpo-2026:%C2%A723.2~1",
    }
    assert (body["removed_statements"], body["downgraded_deadlines"]) == (1, 0)
    assert (body["abstain_reason"], body["error_code"], body["nearest_sections"]) == (
        None,
        None,
        [],
    )
    assert body["timings_ms"] == {"retrieval": 120, "llm": 14800, "total": 14950}
    assert (body["model"], body["prompt_version"]) == ("fake", "answer_v1")
    assert body["disclaimer"].startswith("Keine verbindliche Auskunft.")


def test_hits(client: TestClient) -> None:
    retrieval = client.post(URL, json={"question": QUESTION}).json()["retrieval"]
    assert retrieval["retriever"] == "hybrid"
    assert len(retrieval["hits"]) == 10
    assert retrieval["hits"][0] == {
        "rank": 1,
        "section_id": "rpo-2026:§23.1",
        "label": "§ 23 Abs. 1",
        "document_short_title": "RPO",
        "lexical_rank": 2,
        "lexical_score": 0.081,
        "vector_rank": 1,
        "cosine": 0.874,
        "rrf_score": 0.0325,
        "in_context": True,
        "context_number": 1,
    }
    assert retrieval["hits"][1]["in_context"] is False
    assert retrieval["hits"][1]["context_number"] is None


def test_abstained(make_client: Callable[..., TestClient]) -> None:  # T-A-02
    response = make_client(ask=FakeAsk(ABSTAINED)).post(URL, json={"question": QUESTION})
    assert response.status_code == 200
    body = response.json()
    assert list(body) == FIELDS
    assert (body["answer_status"], body["abstain_reason"]) == ("abstained", "no_relevant_section")
    assert (body["statements"], body["citations"]) == ([], [])
    assert [item["url"] for item in body["nearest_sections"]] == [
        "/sections/rpo-2026:%C2%A712.1",
        "/sections/rpo-2026:%C2%A723.1",
    ]
    assert body["timings_ms"] == {"retrieval": 100, "total": 101}
    assert (body["model"], body["prompt_version"]) == (None, None)


def test_failed_model_is_no_http_error(make_client: Callable[..., TestClient]) -> None:  # T-A-03
    response = make_client(ask=FakeAsk(ERROR)).post(URL, json={"question": QUESTION})
    assert response.status_code == 200
    body = response.json()
    assert list(body) == FIELDS
    assert (body["answer_status"], body["error_code"]) == ("error", "model_timeout")
    assert body["retrieval"]["hits"]
    assert (body["statements"], body["abstain_reason"]) == ([], None)


@pytest.mark.parametrize("answer", [ANSWERED, ABSTAINED, ERROR])
def test_hints_are_filled_in_every_state(  # T-A-15
    make_client: Callable[..., TestClient], answer: object
) -> None:
    ask = FakeAsk(answer)
    body = make_client(ask=ask).post(URL, json={"question": QUESTION, "topic": "failed_exam"})
    body = body.json()
    assert ask.calls[0][:2] == (QUESTION, "failed_exam")
    assert body["topic"] == {"key": "failed_exam", "title": "Prüfung nicht bestanden"}
    assert body["notices"] == [
        {"type": "high_stakes", "text": "Lass dich beraten.", "link": None},
        {"type": "applies_to", "text": "Gilt für alle.", "link": "/sections/rpo-2026:%C2%A733"},
    ]
    assert body["contacts"] == [CONTACT]


def test_terms_link_to_a_section_or_a_page(client: TestClient) -> None:  # T-A-15
    terms = client.post(URL, json={"question": QUESTION}).json()["terms"]
    assert terms[0] == {
        "term": "Fehlversuch",
        "explanation": "Zählt als nicht bestanden.",
        "source_label": "RPO § 23",
        "source_url": "/sections/rpo-2026:%C2%A723.1",
    }
    assert terms[1]["source_url"] == "https://example.org/b"


def test_no_topic(make_client: Callable[..., TestClient]) -> None:
    ask = FakeAsk(replace(ANSWERED, topic=None, timings=Timings(1, 2)))
    assert make_client(ask=ask).post(URL, json={"question": QUESTION}).json()["topic"] is None


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        ('{"question": "1234567"}', "question", "zwischen 8 und 500"),
        (f'{{"question": "{"x" * 501}"}}', "question", "zwischen 8 und 500"),
        ('{"question": "      kurz      "}', "question", "zwischen 8 und 500"),
        ("{}", "question", "fehlt"),
        ('{"question": null}', "question", "kein Text"),
        ('{"question": "Darf ich das?\\u0000"}', "question", "unzulässige Zeichen"),
        ('{"question": "Darf ich das?\\ud800"}', "question", "unzulässige Zeichen"),
        (f'{{"question": "{QUESTION}", "topic": "none"}}', "topic", "Lebenslage"),
        ('["question"]', "body", "kein JSON-Objekt"),
        ('{"question": ', "body", "kein gültiges JSON"),
        ("", "body", "fehlt"),
    ],
)
def test_invalid_input(client: TestClient, body: str, field: str, message: str) -> None:  # T-A-04
    headers = {"Content-Type": "application/json"}
    response = client.post(URL, content=body.encode(), headers=headers)
    assert response.status_code == 422
    problem = response.json()
    assert problem["type"].endswith("/problems/validation_error")
    [error] = problem["errors"]
    assert error["field"] == field
    assert message in error["message"]
    assert message in problem["detail"]


def test_length_limits_include_the_borders(client: TestClient) -> None:  # T-A-04
    for question in ("12345678", "x" * 500, f"  {'x' * 500}  "):
        assert client.post(URL, json={"question": question}).status_code == 200


def test_undecodable_body(client: TestClient) -> None:
    headers = {"Content-Type": "application/json"}
    for content in (b"\xff\xfe\xfd", b"[" * 60_000):
        response = client.post(URL, content=content, headers=headers)
        assert response.status_code == 422
        assert response.json()["type"].endswith("/validation_error")


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", None])
def test_wrong_content_type(client: TestClient, content_type: str | None) -> None:  # T-A-05
    headers = {"Content-Type": content_type} if content_type else {}
    response = client.post(URL, content=b'{"question": "Darf ich das?"}', headers=headers)
    assert response.status_code == 415
    assert response.json()["type"].endswith("/unsupported_media_type")


def test_content_type_with_charset(client: TestClient) -> None:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    response = client.post(URL, content=b'{"question": "Darf ich das?"}', headers=headers)
    assert response.status_code == 200


def test_huge_body_is_refused(client: TestClient) -> None:
    response = client.post(URL, json={"question": "x" * 100_000})
    assert response.status_code == 413
    assert response.json()["title"] == "Anfrage zu groß"
