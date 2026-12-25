"""POST /api/v1/reports (08, section 8a)."""

from fastapi import APIRouter, Depends, Response

from fundstelle.api.dependencies import ServicesDep, require_json
from fundstelle.api.problems import (
    CONTENT_TOO_LARGE,
    INTERNAL_ERROR,
    RATE_LIMITED,
    SERVICE_UNAVAILABLE,
    UNSUPPORTED_MEDIA_TYPE,
    VALIDATION_ERROR,
    ProblemError,
    ProblemType,
    documented,
)
from fundstelle.api.schemas import ReportRequest

ANSWER_NOT_FOUND = ProblemType(
    "answer_not_found",
    404,
    "Antwort nicht gefunden",
    "Eine Antwort mit dieser Anfragekennung gibt es nicht oder nicht mehr.",
)

router = APIRouter()


@router.post(
    "/api/v1/reports",
    status_code=202,
    response_class=Response,
    dependencies=[Depends(require_json)],
    summary="Antwort melden",
    responses=documented(
        ANSWER_NOT_FOUND,
        CONTENT_TOO_LARGE,
        UNSUPPORTED_MEDIA_TYPE,
        VALIDATION_ERROR,
        RATE_LIMITED,
        INTERNAL_ERROR,
        SERVICE_UNAVAILABLE,
    ),
)
def report(body: ReportRequest, services: ServicesDep) -> Response:
    """Eine Antwort als falsch, veraltet, unklar oder aus anderem Grund melden.

    Die Meldung enthält die Frage nicht. Dieselbe Meldung wird nur einmal gespeichert.
    """
    if not services.reports.add(body.request_id, body.reason):
        raise ProblemError(ANSWER_NOT_FOUND)
    return Response(status_code=202)
