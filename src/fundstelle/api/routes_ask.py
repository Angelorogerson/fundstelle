"""POST /api/v1/ask (08, section 3)."""

from fastapi import APIRouter, Depends, Request

from fundstelle.api.dependencies import ServicesDep, require_json
from fundstelle.api.mapping import ask_response, timings_ms
from fundstelle.api.problems import (
    CONTENT_TOO_LARGE,
    INTERNAL_ERROR,
    RATE_LIMITED,
    SERVICE_UNAVAILABLE,
    UNSUPPORTED_MEDIA_TYPE,
    VALIDATION_ERROR,
    documented,
)
from fundstelle.api.schemas import AskRequest, AskResponse

router = APIRouter()


@router.post(
    "/api/v1/ask",
    dependencies=[Depends(require_json)],
    summary="Frage beantworten",
    responses=documented(
        CONTENT_TOO_LARGE,
        UNSUPPORTED_MEDIA_TYPE,
        VALIDATION_ERROR,
        RATE_LIMITED,
        INTERNAL_ERROR,
        SERVICE_UNAVAILABLE,
    ),
)
def ask(body: AskRequest, request: Request, services: ServicesDep) -> AskResponse:
    """Mit Beleg antworten, sich enthalten oder einen Fehler des Modells melden.

    Alle drei Zustände haben den Status 200 (ADR-0009).
    """
    answer = services.ask.ask(body.question, topic=body.topic, request_id=request.state.request_id)
    request.state.log.update(
        answer_status=answer.status,
        abstain_reason=answer.abstain_reason,
        error_code=answer.error_code,
        timings_ms=timings_ms(answer.timings),
    )
    return ask_response(answer)
