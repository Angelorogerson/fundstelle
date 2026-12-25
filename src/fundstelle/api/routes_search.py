"""GET /api/v1/search (08, section 4)."""

from collections.abc import Sequence
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from fundstelle.api.dependencies import ServicesDep
from fundstelle.api.mapping import hit_item
from fundstelle.api.problems import (
    INTERNAL_ERROR,
    RATE_LIMITED,
    SERVICE_UNAVAILABLE,
    VALIDATION_ERROR,
    documented,
)
from fundstelle.api.schemas import NO_NUL, SearchResponse
from fundstelle.domain.answer import RetrievalHit
from fundstelle.domain.models import Retriever, SearchHit
from fundstelle.services.container import Services

router = APIRouter()

SearchText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=500, pattern=NO_NUL),
    Query(description="Suchtext"),
]


@router.get(
    "/api/v1/search",
    summary="Nur suchen, ohne Sprachmodell",
    responses=documented(VALIDATION_ERROR, RATE_LIMITED, INTERNAL_ERROR, SERVICE_UNAVAILABLE),
)
def search(
    q: SearchText,
    request: Request,
    services: ServicesDep,
    retriever: Annotated[Retriever, Query(description="Suchverfahren")] = Retriever.HYBRID,
    limit: Annotated[int, Query(ge=1, le=20, description="Anzahl Treffer")] = 10,
) -> SearchResponse:
    """Die Rangliste, aus der eine Antwort ihre Quellen nimmt."""
    started = perf_counter()
    hits = services.search.search(q, retriever)[:limit]
    retrieval = _milliseconds_since(started)
    items = [hit_item(hit) for hit in _described(services, hits)]
    timings = {"retrieval": retrieval, "total": _milliseconds_since(started)}
    request.state.log["timings_ms"] = timings
    return SearchResponse(
        retriever=retriever,
        hits=items,
        timings_ms=timings,
        embedding_model=services.embedder.model_name,
    )


def _described(services: Services, hits: Sequence[SearchHit]) -> list[RetrievalHit]:
    """Add label and document to each hit."""
    documents = services.documents.list_documents(include_inactive=True)
    titles = {document.info.doc_key: document.info.short_title for document in documents}
    sections = services.documents.get_sections([hit.section_id for hit in hits])
    labels = {section.section_id: section.label for section in sections}
    return [
        RetrievalHit(hit, labels[hit.section_id], titles[hit.section_id.partition(":")[0]])
        for hit in hits
        if hit.section_id in labels
    ]


def _milliseconds_since(started: float) -> int:
    return round((perf_counter() - started) * 1000)
