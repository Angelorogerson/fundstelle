"""T-I-05 and T-I-06: embeddings and vector search on a real database."""

from dataclasses import replace

import pytest
from sqlalchemy import Engine

from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.vector import SqlEmbeddingRepository, SqlVectorSearch
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.services.index import IndexService
from tests.integration.test_ingest import REQUEST, service

FAKE = FakeEmbedder()


@pytest.fixture
def documents(engine: Engine) -> SqlDocumentRepository:
    repository = SqlDocumentRepository(engine)
    service(repository).ingest(REQUEST)
    return repository


def test_index_computes_only_what_is_missing(
    engine: Engine, documents: SqlDocumentRepository
) -> None:
    index = IndexService(FAKE, SqlEmbeddingRepository(engine))
    assert (index.index(), index.index(), index.index(rebuild=True)) == (9, 0, 9)
    service(documents, max_chars=1200).ingest(REQUEST)  # replaces all sections
    assert index.index() == 8


def test_identical_text_has_similarity_one(  # T-I-05
    engine: Engine, documents: SqlDocumentRepository
) -> None:
    IndexService(FAKE, SqlEmbeddingRepository(engine)).index()
    [section] = documents.get_sections(["spo-2024:§3a"])
    search = SqlVectorSearch(engine, "fake")
    hits = search.search(FAKE.embed_query(section.search_text), 3)
    assert (hits[0].section_id, hits[0].rank) == ("spo-2024:§3a", 1)
    assert hits[0].score == pytest.approx(1)
    assert hits[0].score > hits[1].score >= hits[2].score
    assert search.search(FAKE.embed_query(section.search_text), 3) == hits
    assert SqlVectorSearch(engine, "other").search(FAKE.embed_query("x"), 3) == []


def test_only_the_active_version_is_found(  # T-I-06
    engine: Engine, documents: SqlDocumentRepository
) -> None:
    service(documents).ingest(replace(REQUEST, doc_key="spo-2025", activate=False))
    IndexService(FAKE, SqlEmbeddingRepository(engine)).index()

    def found() -> set[str]:
        hits = SqlVectorSearch(engine, "fake").search(FAKE.embed_query("Prüfung"), 20)
        return {hit.section_id.split(":")[0] for hit in hits}

    assert found() == {"spo-2024"}
    documents.activate("spo-2025")
    assert found() == {"spo-2025"}
    assert len(documents.get_sections(["spo-2024:§1"])) == 1
