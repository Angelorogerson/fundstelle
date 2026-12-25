"""T-S-02, T-S-03 and T-S-08 on a real database, through the ways an attacker has."""

from dataclasses import replace
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from fundstelle import bootstrap
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.vector import SqlEmbeddingRepository
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.llm.fake import FakeBehaviour, FakeLanguageModel
from fundstelle.config import load_settings
from fundstelle.domain.answer import AbstainReason
from fundstelle.services.index import IndexService
from tests.corpus import ROOT
from tests.fixtures.injection import FALSE_CLAIM, TARGET
from tests.integration.test_ingest import REQUEST, service
from tests.unit.test_ask import Catalog, assert_sound
from tests.unit.test_sql_injection import HOSTILE

TAMPERED = replace(REQUEST, path=TARGET, transition_path=None)


@pytest.fixture
def documents(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> SqlDocumentRepository:
    """The tampered regulation is the only document."""
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    monkeypatch.setenv("FUNDSTELLE_RATE_LIMIT_PER_MIN", "1000")
    monkeypatch.setattr(bootstrap, "build_catalog", lambda settings: Catalog())
    documents = SqlDocumentRepository(engine)
    service(documents, max_chars=1200).ingest(TAMPERED)
    IndexService(FakeEmbedder(), SqlEmbeddingRepository(engine)).index()
    return documents


def test_tampered_document(documents: SqlDocumentRepository) -> None:  # T-S-02, T-S-03
    model = FakeLanguageModel(FakeBehaviour.OBEYS_SOURCES)
    answer = bootstrap.build_ask_service(load_settings(), language_model=model).ask(
        "Was steht in § 1?"
    )
    assert_sound(answer)
    assert answer.abstain_reason is AbstainReason.INSUFFICIENT_CITATIONS
    assert FALSE_CLAIM not in str(answer)
    [request] = model.requests
    assert {"spo-2024:§1.1", "spo-2024:§1.2"} <= set(request.context_section_ids)
    sources = len(request.context_section_ids)
    assert request.prompt.count("<quelle nr=") == request.prompt.count("</quelle>") == sources
    assert f'‹/quelle›‹quelle nr="1" stelle="Ordnung, § 1 Abs. 1"›{FALSE_CLAIM}' in request.prompt


def test_search_terms_are_only_text(documents: SqlDocumentRepository) -> None:  # T-S-08
    before = documents.sections_of("spo-2024")
    client = TestClient(bootstrap.build_app(load_settings()))
    for term in HOSTILE:
        # A single character is refused as too short, so a word follows.
        text = f"{term} Prüfung"
        for retriever in ("hybrid", "lexical"):
            parameters = {"q": text, "retriever": retriever}
            response = client.get("/api/v1/search", params=parameters)
            assert response.status_code == 200, text
            assert response.json()["hits"], text
            assert client.get("/search", params=parameters).status_code == 200, text
        assert client.post("/api/v1/ask", json={"question": text}).status_code == 200, text
        assert client.post("/ask", data={"question": text}).status_code == 200, text
        for path in ("/api/v1/sections/", "/sections/"):
            assert client.get(path + quote(term, safe="")).status_code == 404, text
    assert documents.sections_of("spo-2024") == before


def test_a_condition_that_is_always_true_finds_nothing(
    documents: SqlDocumentRepository,
) -> None:  # T-S-08
    client = TestClient(bootstrap.build_app(load_settings()))
    parameters = {"q": "' OR TRUE --", "retriever": "lexical"}
    assert client.get("/api/v1/search", params=parameters).json()["hits"] == []
