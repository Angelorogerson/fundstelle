"""Composition root: reads settings and wires adapters to services."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine

from fundstelle.adapters.content.yaml_catalog import YamlCatalog
from fundstelle.adapters.db.lexical import SqlLexicalSearch, temporary_search
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.vector import SqlEmbeddingRepository, SqlVectorSearch
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.embedding.memory import MemoryVectorSearch
from fundstelle.adapters.llm.fake import FakeLanguageModel
from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.adapters.system.null import NullQueryLog
from fundstelle.config import (
    ConfigurationError,
    EmbeddingBackend,
    LexicalMatch,
    LlmMode,
    Settings,
    check_startup,
    load_settings,
)
from fundstelle.domain.fusion import FusionWeights
from fundstelle.domain.models import Section
from fundstelle.ports.content import ContentCatalog
from fundstelle.ports.embedding import Embedder, EmbeddingRepository
from fundstelle.ports.llm import LanguageModel
from fundstelle.ports.logging import QueryLog
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.ports.search import LexicalSearch, VectorSearch
from fundstelle.services.ask import AskService
from fundstelle.services.container import Services
from fundstelle.services.index import IndexService
from fundstelle.services.ingest import IngestService
from fundstelle.services.search import SearchService

if TYPE_CHECKING:
    from fastapi import FastAPI


def _engine(settings: Settings) -> Engine:
    # Connections are opened on first use, so a dry run works without a database.
    return create_engine(settings.database_url.get_secret_value())


def build_repository(settings: Settings) -> DocumentRepository:
    return SqlDocumentRepository(_engine(settings))


def build_ingest_service(settings: Settings) -> IngestService:
    return IngestService(PypdfReader(), build_repository(settings), settings.chunk_max_chars)


def build_embedder(settings: Settings) -> Embedder:
    return _embedder(settings.embedding_backend, settings.embedding_model)


@lru_cache(maxsize=1)
def _embedder(backend: EmbeddingBackend, model: str) -> Embedder:
    if backend is EmbeddingBackend.FAKE:
        return FakeEmbedder()
    # Imported here, because loading the runtime takes time that most commands do not need.
    from fundstelle.adapters.embedding.onnx import OnnxEmbedder

    return OnnxEmbedder(model)


def build_embedding_repository(settings: Settings) -> EmbeddingRepository:
    return SqlEmbeddingRepository(_engine(settings))


def build_index_service(settings: Settings) -> IndexService:
    return IndexService(build_embedder(settings), build_embedding_repository(settings))


def build_search_service(settings: Settings) -> SearchService:
    engine = _engine(settings)
    embedder = build_embedder(settings)
    return _search_service(
        settings,
        SqlLexicalSearch(engine, match_any=settings.lexical_match is LexicalMatch.ANY),
        SqlVectorSearch(engine, embedder.model_name),
        embedder,
    )


@contextmanager
def comparison_search_service(
    settings: Settings, sections: Sequence[Section]
) -> Iterator[SearchService]:
    """Search the given chunks instead of the stored ones."""
    embedder = build_embedder(settings)
    vectors = {s.section_id: embedder.embed_passage(s.search_text) for s in sections}
    match_any = settings.lexical_match is LexicalMatch.ANY
    with temporary_search(_engine(settings), sections, match_any=match_any) as lexical:
        yield _search_service(settings, lexical, MemoryVectorSearch(vectors), embedder)


def _search_service(
    settings: Settings, lexical: LexicalSearch, vector: VectorSearch, embedder: Embedder
) -> SearchService:
    return SearchService(
        lexical,
        vector,
        embedder,
        k_lexical=settings.k_lexical,
        k_vector=settings.k_vector,
        weights=FusionWeights(
            settings.rrf_k, settings.rrf_weight_lexical, settings.rrf_weight_vector
        ),
    )


def build_language_model(settings: Settings) -> LanguageModel:
    if settings.llm_mode is LlmMode.FAKE:
        return FakeLanguageModel()
    raise ConfigurationError(f"FUNDSTELLE_LLM_MODE={settings.llm_mode} ist noch nicht verfügbar")


def build_catalog(settings: Settings) -> ContentCatalog:
    return YamlCatalog(
        topics_file=settings.topics_file,
        terms_file=settings.terms_file,
        contacts_file=settings.contacts_file,
        examples_file=settings.examples_file,
    )


def build_query_log(settings: Settings) -> QueryLog:
    return NullQueryLog()


def build_ask_service(
    settings: Settings, *, language_model: LanguageModel | None = None
) -> AskService:
    """`language_model` replaces the configured one, for recording and evaluation."""
    raise NotImplementedError


def build_services(settings: Settings) -> Services:
    return Services(
        settings=settings,
        ask=build_ask_service(settings),
        search=build_search_service(settings),
        documents=build_repository(settings),
        embeddings=build_embedding_repository(settings),
        embedder=build_embedder(settings),
        catalog=build_catalog(settings),
        query_log=build_query_log(settings),
    )


def build_app(settings: Settings | None = None) -> "FastAPI":
    """The whole web application; target of `uvicorn --factory`."""
    # Imported here, because commands of the operator need neither FastAPI nor templates.
    from fundstelle.api.app import create_app
    from fundstelle.web.routes import install

    settings = settings or load_settings()
    check_startup(settings)
    app = create_app(build_services(settings))
    install(app)
    return app
