"""Everything the HTTP shells need, built once at start."""

from dataclasses import dataclass

from fundstelle.config import Settings
from fundstelle.ports.content import ContentCatalog
from fundstelle.ports.embedding import Embedder, EmbeddingRepository
from fundstelle.ports.logging import QueryLog
from fundstelle.ports.reports import ReportRepository
from fundstelle.ports.repositories import DocumentRepository
from fundstelle.services.ask import AskService
from fundstelle.services.search import SearchService


@dataclass(frozen=True)
class Services:
    """Routes read this from `app.state.services`; tests put stand-ins into it."""

    settings: Settings
    ask: AskService
    search: SearchService
    documents: DocumentRepository
    embeddings: EmbeddingRepository
    embedder: Embedder
    catalog: ContentCatalog
    query_log: QueryLog
    reports: ReportRepository
