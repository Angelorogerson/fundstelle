"""Composition root: reads settings and wires adapters to services."""

import logging
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine

from fundstelle.adapters.content.yaml_catalog import YamlCatalog
from fundstelle.adapters.db.app_role import refresh_app_role, set_up_app_role
from fundstelle.adapters.db.lexical import SqlLexicalSearch, temporary_search
from fundstelle.adapters.db.query_log import SqlQueryLog
from fundstelle.adapters.db.rate_counter import SqlRateCounter, prune_rate_counters
from fundstelle.adapters.db.reports import SqlReportRepository
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.statistics import SqlStatistics
from fundstelle.adapters.db.usage import SqlUsageCounter
from fundstelle.adapters.db.vector import SqlEmbeddingRepository, SqlVectorSearch
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.embedding.memory import MemoryVectorSearch
from fundstelle.adapters.llm.fake import FakeLanguageModel
from fundstelle.adapters.llm.ollama import OllamaLanguageModel
from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.adapters.llm.replay import ReplayLanguageModel
from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.adapters.system.clock import SystemClock
from fundstelle.config import (
    ConfigurationError,
    EmbeddingBackend,
    LexicalMatch,
    LlmMode,
    Settings,
    check_startup,
    load_settings,
)
from fundstelle.domain.abstention import Thresholds
from fundstelle.domain.fusion import FusionWeights
from fundstelle.domain.models import Section
from fundstelle.ports.content import ContentCatalog
from fundstelle.ports.embedding import Embedder, EmbeddingRepository
from fundstelle.ports.llm import LanguageModel
from fundstelle.ports.logging import QueryLog
from fundstelle.ports.reports import ReportRepository
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.ports.search import LexicalSearch, VectorSearch
from fundstelle.services.ask import AskService
from fundstelle.services.container import Services
from fundstelle.services.index import IndexService
from fundstelle.services.ingest import IngestService
from fundstelle.services.recording import CapturingLanguageModel, RecordingService
from fundstelle.services.search import SearchService
from fundstelle.services.weekly import WeeklyService

if TYPE_CHECKING:
    from fastapi import FastAPI

    from fundstelle.api.rate_limit import RateCounter

_CONNECT_TIMEOUT_S = 10


def _engine(settings: Settings) -> Engine:
    return _shared_engine(settings.database_url.get_secret_value())


@lru_cache(maxsize=1)
def _shared_engine(database_url: str) -> Engine:
    """One pool for all adapters. Connections are opened on first use."""
    return create_engine(
        database_url,
        # The text of a database error would quote the question.
        hide_parameters=True,
        # The free database falls asleep and drops its connections.
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": _CONNECT_TIMEOUT_S,
            # Prepared statements fail behind a transaction pooler and after a migration.
            "prepare_threshold": None,
        },
    )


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
    check_startup(settings)
    if settings.llm_mode is not LlmMode.REPLAY:
        return _live_model(settings, settings.llm_mode)
    fallback = settings.llm_fallback_mode
    return ReplayLanguageModel(
        settings.replay_file, None if fallback is None else _live_model(settings, fallback)
    )


def build_catalog(settings: Settings) -> ContentCatalog:
    return YamlCatalog(
        topics_file=settings.topics_file,
        terms_file=settings.terms_file,
        contacts_file=settings.contacts_file,
        examples_file=settings.examples_file,
    )


def build_query_log(settings: Settings) -> QueryLog:
    return SqlQueryLog(_engine(settings))


def build_ask_service(
    settings: Settings, *, language_model: LanguageModel | None = None
) -> AskService:
    """`language_model` replaces the configured one, for recording and evaluation."""
    return AskService(
        build_search_service(settings),
        build_repository(settings),
        language_model or build_language_model(settings),
        build_catalog(settings),
        build_query_log(settings),
        SystemClock(),
        prompt_template=_load_prompt(settings.prompt_version),
        prompt_version=settings.prompt_version,
        llm_mode=settings.llm_mode.value,
        thresholds=Thresholds(settings.abstain_min_cos, settings.abstain_min_lex),
        context_sections=settings.context_n,
        context_chars=settings.context_max_chars,
        min_question_chars=settings.min_question_chars,
        max_question_chars=settings.max_question_chars,
        blocked_paths=_blocked_paths(settings.blocked_sections),
    )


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
        reports=build_reports(settings),
    )


def build_app(settings: Settings | None = None) -> "FastAPI":
    """The whole web application; target of `uvicorn --factory`."""
    # Imported here, because commands of the operator need neither FastAPI nor templates.
    from fundstelle.api.app import create_app
    from fundstelle.web.legal import check_legal_pages
    from fundstelle.web.routes import install

    settings = settings or load_settings()
    check_startup(settings)
    check_legal_pages(settings)
    app = create_app(
        build_services(settings),
        rate_counter=build_rate_counter(settings),
        housekeeping=lambda: delete_expired(settings),
    )
    install(app)
    report_errors(settings)
    return app


_PROMPTS = Path("prompts")
_BLOCKED_PATH = re.compile(r"[a-z]+:(?:§\d+[a-z]?(?:\.\d+)?|praeambel)")


def _load_prompt(version: str) -> str:
    path = _PROMPTS / f"{version}.txt"
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigurationError(
            f"FUNDSTELLE_PROMPT_VERSION: {path.as_posix()} gibt es nicht"
        ) from None


def _blocked_paths(value: str) -> tuple[str, ...]:
    """Split the list. A typing error must not leave a section unblocked unnoticed."""
    paths = tuple(part.strip() for part in value.split(",") if part.strip())
    if wrong := [path for path in paths if not _BLOCKED_PATH.fullmatch(path)]:
        raise ConfigurationError(
            f"FUNDSTELLE_BLOCKED_SECTIONS: {', '.join(wrong)} ist kein Pfad wie rpo:§23."
            " Mehrere Pfade trennt ein Komma"
        )
    return paths


def delete_expired(settings: Settings, days: int | None = None) -> dict[str, int]:
    """Delete what has reached its retention period (NFA-10).

    Return the number of deleted rows for each table. `days` replaces the configured period
    of the query log and of closed reports.
    """
    days = days or settings.query_log_retention_days
    return {
        "query_log": SqlQueryLog(_engine(settings)).prune(days),
        "answer_reports": build_reports(settings).prune(days),
        "rate_counters": prune_rate_counters(_engine(settings)),
    }


def _live_model(settings: Settings, mode: LlmMode) -> LanguageModel:
    """Any mode but replay, which `check_startup` rejects as a fallback."""
    if mode is LlmMode.OLLAMA:
        return OllamaLanguageModel(
            settings.ollama_url,
            settings.ollama_model,
            timeout_s=settings.llm_timeout_s,
            clock=SystemClock(),
        )
    if mode is LlmMode.OPENAI_COMPAT:
        return OpenAiCompatibleLanguageModel(
            settings.llm_api_base,
            settings.llm_api_model,
            settings.llm_api_key,
            timeout_s=settings.llm_timeout_s,
            daily_limit=settings.llm_daily_limit,
            usage=SqlUsageCounter(_engine(settings)),
            clock=SystemClock(),
        )
    return FakeLanguageModel()


def build_recording_service(settings: Settings, out: Path) -> RecordingService:
    if settings.llm_mode is LlmMode.REPLAY:
        raise ConfigurationError(
            "Aufzeichnen braucht ein Sprachmodell, FUNDSTELLE_LLM_MODE=replay hat keines"
        )
    model = CapturingLanguageModel(build_language_model(settings))
    ask = build_ask_service(settings, language_model=model)
    return RecordingService(ask.ask, model, SystemClock(), out)


def build_reports(settings: Settings) -> ReportRepository:
    return SqlReportRepository(_engine(settings))


def build_rate_counter(settings: Settings) -> "RateCounter":
    """The limit of the database, with the counter in memory for the time of a failure."""
    from fundstelle.api.rate_limit import MemoryRateCounter

    return SqlRateCounter(
        _engine(settings), MemoryRateCounter().hit, limit=settings.rate_limit_per_min
    )


def set_up_role(settings: Settings) -> int:
    """Set up the restricted role of the service; return the number of its tables."""
    password = settings.app_role_password.get_secret_value()
    if not password:
        raise ConfigurationError("FUNDSTELLE_APP_ROLE_PASSWORD fehlt")
    return set_up_app_role(_engine(settings), password)


def refresh_role(settings: Settings) -> bool:
    """Set the rights of this role again, as after a migration; False if it does not exist."""
    return refresh_app_role(_engine(settings))


def build_weekly_service(settings: Settings) -> WeeklyService:
    return WeeklyService(
        SqlStatistics(_engine(settings)), SystemClock(), daily_limit=settings.llm_daily_limit
    )


def report_errors(settings: Settings) -> bool:
    """Send every logged exception to Sentry; False if no address is set.

    Must follow `create_app`, which replaces the handlers of the logger.
    """
    dsn = settings.sentry_dsn.get_secret_value()
    if not dsn:
        return False
    # Imported here, because most commands and tests run without Sentry.
    from fundstelle.adapters.system.sentry import SentryHandler
    from fundstelle.api.logs import REQUEST_ID

    logging.getLogger("fundstelle").addHandler(
        SentryHandler(dsn, settings.env.value, REQUEST_ID.get)
    )
    return True


def rehearse_alarm(settings: Settings) -> None:
    """Send one harmless error to Sentry, the same way as a real one."""
    from fundstelle.adapters.system.sentry import RehearsalError

    if not report_errors(settings):
        raise ConfigurationError("FUNDSTELLE_SENTRY_DSN fehlt")
    try:
        raise RehearsalError
    except RehearsalError:
        logging.getLogger("fundstelle").exception("alarm_rehearsal")
