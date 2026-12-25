"""T-A-07: GET /api/v1/search."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from fundstelle.domain.models import Retriever
from tests.api.standins import FakeAsk, FakeSearch

URL = "/api/v1/search"
LEXICAL = {"lexical_rank", "lexical_score"}
VECTOR = {"vector_rank", "cosine"}


@pytest.mark.parametrize(
    ("retriever", "empty"), [("hybrid", set()), ("lexical", VECTOR), ("vector", LEXICAL)]
)
def test_three_retrievers(
    make_client: Callable[..., TestClient], retriever: str, empty: set[str]
) -> None:
    ask, search = FakeAsk(), FakeSearch()
    client = make_client(ask=ask, search=search)
    response = client.get(URL, params={"q": "  Prüfung  ", "retriever": retriever})
    assert response.status_code == 200
    body = response.json()
    assert list(body) == ["retriever", "hits", "timings_ms", "embedding_model"]
    assert body["retriever"] == retriever
    assert body["embedding_model"] == "test-model"
    assert set(body["timings_ms"]) == {"retrieval", "total"}
    hit = body["hits"][0]
    assert {name for name in LEXICAL | VECTOR if hit[name] is None} == empty
    assert (hit["section_id"], hit["label"]) == ("rpo-2026:§12.1", "§ 12 Abs. 1")
    assert hit["document_short_title"] == "Kurztitel rpo-2026"
    assert (hit["in_context"], hit["context_number"]) == (False, None)
    assert search.calls == [("Prüfung", Retriever(retriever))]
    assert ask.calls == []


def test_defaults_and_limit(client: TestClient) -> None:
    body = client.get(URL, params={"q": "Prüfung"}).json()
    assert body["retriever"] == "hybrid"
    assert [hit["rank"] for hit in body["hits"]] == [1, 2, 3, 4]
    assert len(client.get(URL, params={"q": "Prüfung", "limit": 2}).json()["hits"]) == 2


@pytest.mark.parametrize(
    ("params", "field", "message"),
    [
        ({}, "q", "fehlt"),
        ({"q": " x "}, "q", "zu kurz"),
        ({"q": "x" * 501}, "q", "zu lang"),
        ({"q": "Prüfung\x00"}, "q", "enthält unzulässige Zeichen"),
        ({"q": "Prüfung", "retriever": "magic"}, "retriever", "unbekannter Wert"),
        ({"q": "Prüfung", "limit": 0}, "limit", "zu klein"),
        ({"q": "Prüfung", "limit": 21}, "limit", "zu groß"),
        ({"q": "Prüfung", "limit": "viele"}, "limit", "keine ganze Zahl"),
    ],
)
def test_invalid_parameters(
    client: TestClient, params: dict[str, object], field: str, message: str
) -> None:
    response = client.get(URL, params=params)
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": field, "message": message}]
