"""Composition root: reads settings and wires adapters to services."""

from sqlalchemy import create_engine

from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.config import Settings
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.services.ingest import IngestService


def build_repository(settings: Settings) -> DocumentRepository:
    # Connections are opened on first use, so a dry run works without a database.
    return SqlDocumentRepository(create_engine(settings.database_url.get_secret_value()))


def build_ingest_service(settings: Settings) -> IngestService:
    return IngestService(PypdfReader(), build_repository(settings), settings.chunk_max_chars)
