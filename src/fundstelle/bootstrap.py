"""Composition root: reads settings and wires adapters to services."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine

from fundstelle.adapters.db.lexical import SqlLexicalSearch, temporary_search
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.config import LexicalMatch, Settings
from fundstelle.domain.models import Section
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.services.ingest import IngestService
from fundstelle.services.search import SearchService


def _engine(settings: Settings) -> Engine:
    # Connections are opened on first use, so a dry run works without a database.
    return create_engine(settings.database_url.get_secret_value())


def build_repository(settings: Settings) -> DocumentRepository:
    return SqlDocumentRepository(_engine(settings))


def build_ingest_service(settings: Settings) -> IngestService:
    return IngestService(PypdfReader(), build_repository(settings), settings.chunk_max_chars)


def build_search_service(settings: Settings) -> SearchService:
    match_any = settings.lexical_match is LexicalMatch.ANY
    return SearchService(
        SqlLexicalSearch(_engine(settings), match_any=match_any), settings.k_lexical
    )


@contextmanager
def comparison_search_service(
    settings: Settings, sections: Sequence[Section]
) -> Iterator[SearchService]:
    """Search the given chunks instead of the stored ones."""
    match_any = settings.lexical_match is LexicalMatch.ANY
    with temporary_search(_engine(settings), sections, match_any=match_any) as lexical:
        yield SearchService(lexical, settings.k_lexical)
