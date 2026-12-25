"""State of the process and of the service (08, section 7)."""

from fastapi import APIRouter

from fundstelle import __version__
from fundstelle.api.dependencies import ServicesDep
from fundstelle.api.problems import SERVICE_UNAVAILABLE, ProblemError, documented
from fundstelle.api.schemas import HealthResponse, ReadyResponse

router = APIRouter()


@router.get("/health", summary="Prozess lebt")
def health() -> HealthResponse:
    """Fragt die Datenbank nie ab, weil jede Abfrage sie wach hält.

    An der Version erkennt die Auslieferung, dass die neue Fassung läuft.
    """
    return HealthResponse(version=__version__)


@router.get("/ready", summary="Bereit zum Antworten", responses=documented(SERVICE_UNAVAILABLE))
def ready(services: ServicesDep) -> ReadyResponse:
    """Datenbank erreichbar, Dokument aktiv, alle Vektoren vorhanden."""
    documents = services.documents.list_documents(include_inactive=False)
    if not documents:
        raise ProblemError(SERVICE_UNAVAILABLE, "Es ist kein Dokument aktiv.")
    active = {document.info.doc_key for document in documents}
    model = services.embedder.model_name
    missing = [
        section_id
        for section_id in services.embeddings.missing(model)
        if section_id.partition(":")[0] in active
    ]
    if missing:
        raise ProblemError(
            SERVICE_UNAVAILABLE,
            f"Für {len(missing)} Abschnitte fehlen Vektoren. Bitte 'fundstelle index' ausführen.",
        )
    return ReadyResponse(
        documents=len(documents),
        sections=sum(document.section_count for document in documents),
        embedding_model=model,
        llm_mode=services.settings.llm_mode,
    )
