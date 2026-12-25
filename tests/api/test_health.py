"""T-A-10 and T-A-14: GET /health and GET /ready."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from fundstelle import __version__
from tests.api.standins import FakeDocuments, FakeEmbeddings, document

DOWN = OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_ready(client: TestClient) -> None:  # T-A-10
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "documents": 2,
        "sections": 6,
        "embedding_model": "test-model",
        "embeddings_complete": True,
        "llm_mode": "fake",
    }


def test_database_down(make_client: Callable[..., TestClient]) -> None:  # T-A-10
    client = make_client(documents=FakeDocuments(error=DOWN))
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["type"].endswith("/problems/service_unavailable")


def test_health_names_the_version(make_client: Callable[..., TestClient]) -> None:
    """T-A-10 and T-E-10: it works without any service, so it cannot wake the database."""
    client = make_client(documents=None, embeddings=None, embedder=None, search=None, ask=None)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_missing_embeddings(make_client: Callable[..., TestClient]) -> None:  # T-A-14
    incomplete = FakeEmbeddings("rpo-2026:§1", "rpo-2026:§2", "rpo-2021:§1")
    response = make_client(embeddings=incomplete).get("/ready")
    assert response.status_code == 503
    assert response.json()["detail"].startswith("Für 2 Abschnitte fehlen Vektoren.")


def test_only_active_sections_need_embeddings(make_client: Callable[..., TestClient]) -> None:
    assert make_client(embeddings=FakeEmbeddings("rpo-2021:§1")).get("/ready").is_success


def test_empty_database_is_not_ready(make_client: Callable[..., TestClient]) -> None:
    documents = FakeDocuments([document("rpo-2021", active=False)])
    response = make_client(documents=documents).get("/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "Es ist kein Dokument aktiv."
