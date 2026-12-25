"""Documents, their sections and the life situations (08, sections 4a to 6)."""

from typing import Annotated

from fastapi import APIRouter, Path

from fundstelle.api.dependencies import ServicesDep
from fundstelle.api.mapping import document_item, section_response
from fundstelle.api.problems import (
    INTERNAL_ERROR,
    SECTION_NOT_FOUND,
    SERVICE_UNAVAILABLE,
    VALIDATION_ERROR,
    ProblemError,
    documented,
)
from fundstelle.api.schemas import (
    NO_NUL,
    DocumentsResponse,
    SectionResponse,
    TopicItem,
    TopicsResponse,
)

router = APIRouter()


@router.get("/api/v1/topics", summary="Lebenslagen", responses=documented(INTERNAL_ERROR))
def topics(services: ServicesDep) -> TopicsResponse:
    """Lebenslagen mit Beispielfragen in der gepflegten Reihenfolge."""
    return TopicsResponse(
        topics=[TopicItem.model_validate(topic) for topic in services.catalog.topics()]
    )


@router.get(
    "/api/v1/documents",
    summary="Aktive Dokumente",
    responses=documented(INTERNAL_ERROR, SERVICE_UNAVAILABLE),
)
def documents(services: ServicesDep) -> DocumentsResponse:
    """Die Ordnungen, aus denen geantwortet wird."""
    found = services.documents.list_documents(include_inactive=False)
    found.sort(key=lambda document: document.info.doc_type)
    return DocumentsResponse(documents=[document_item(document) for document in found])


@router.get(
    "/api/v1/sections/{section_id}",
    summary="Abschnitt im Original",
    responses=documented(SECTION_NOT_FOUND, VALIDATION_ERROR, INTERNAL_ERROR, SERVICE_UNAVAILABLE),
)
def section(
    section_id: Annotated[str, Path(pattern=NO_NUL, description="z. B. rpo-2026:§23.1")],
    services: ServicesDep,
) -> SectionResponse:
    """Auch Abschnitte inaktiver Fassungen, damit Links in alten Antworten gültig bleiben."""
    found = services.documents.get_sections([section_id])
    if not found:
        raise ProblemError(SECTION_NOT_FOUND)
    doc_key = section_id.partition(":")[0]
    [document] = (
        document
        for document in services.documents.list_documents(include_inactive=True)
        if document.info.doc_key == doc_key
    )
    neighbours = services.documents.sections_of(doc_key) if found[0].refs else []
    return section_response(found[0], document, neighbours)
