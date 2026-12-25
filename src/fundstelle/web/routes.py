"""Pages and fragments (09).

Paths: `GET /`, `POST /ask` (form fields `question` and optionally `topic`; a fragment
for HTMX, a whole page without JavaScript), `POST /reports` (form fields `request_id` and
`reason`, answered in the same way), `GET /search`, `GET /sections/{section_id}`, the legal
pages and static files below `/static`. The contract with the API is in `api.app`.
"""

from typing import Annotated, cast

from fastapi import APIRouter, FastAPI, Form, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from fundstelle.config import Environment
from fundstelle.domain.errors import InvalidQuestionError, UnknownTopicError
from fundstelle.domain.models import Retriever, StoredDocument
from fundstelle.domain.reports import ReportReason
from fundstelle.services.container import Services
from fundstelle.web.legal import PAGES, legal_page
from fundstelle.web.notices import beta_notice
from fundstelle.web.templating import STATIC, render
from fundstelle.web.views import (
    AnswerView,
    answer_view,
    doc_key_of,
    related_ids,
    retrieval_hits,
    section_view,
)

_MIN_QUERY_CHARS = 2
_MAX_HITS = 10
_SEARCH_MODES = {
    Retriever.HYBRID: "Volltext und Bedeutung",
    Retriever.LEXICAL: "Nur Volltext",
    Retriever.VECTOR: "Nur Bedeutung",
}

router = APIRouter(include_in_schema=False)


def install(app: FastAPI) -> None:
    """Add pages and static files to the application built by `api.app.create_app`."""
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    app.include_router(router)
    app.state.html_error = html_error


@router.get("/")
def start(request: Request) -> Response:
    return _ask_page(request)


@router.post("/ask")
def ask(
    request: Request,
    question: Annotated[str, Form()] = "",
    topic: Annotated[str, Form()] = "",
) -> Response:
    if _is_cross_site(request):
        return html_error(
            request,
            403,
            "Frage nicht angenommen",
            "Diese Frage hat eine andere Website abgeschickt. Bitte stelle sie hier selbst.",
        )
    services = _services(request)
    try:
        answer = services.ask.ask(question, topic=topic or None, request_id=_request_id(request))
    except InvalidQuestionError:
        settings = services.settings
        limits = f"{settings.min_question_chars} bis {settings.max_question_chars}"
        return _rejected(request, question, f"Bitte stelle eine Frage mit {limits} Zeichen.")
    except UnknownTopicError:
        return _rejected(
            request, question, "Diese Lebenslage gibt es nicht. Bitte sende die Frage noch einmal."
        )
    _add_to_log(
        request,
        answer_status=answer.status,
        abstain_reason=answer.abstain_reason,
        error_code=answer.error_code,
    )
    view = answer_view(answer, services.catalog.terms())
    if _is_htmx(request):
        return _html(
            "answer_fragment.html",
            200,
            **_controls(services, question, topics_open=False),
            view=view,
            request_id=_request_id(request),
            examples=services.catalog.examples(),
        )
    return _ask_page(request, question, view=view)


class ReportForm(BaseModel):
    """More fields are refused, so that nobody sends text by accident (08, section 8a)."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    reason: ReportReason


@router.post("/reports")
def report(request: Request, form: Annotated[ReportForm, Form()]) -> Response:
    """Report an answer (US-23)."""
    if _is_cross_site(request):
        return html_error(
            request,
            403,
            "Meldung nicht angenommen",
            "Diese Meldung hat eine andere Website abgeschickt. Bitte melde die Antwort hier"
            " selbst.",
        )
    services = _services(request)
    if not _is_storable(form.request_id) or not services.reports.add(form.request_id, form.reason):
        return html_error(
            request,
            404,
            "Meldung nicht möglich",
            "Diese Antwort ist nicht mehr bekannt. Bitte stelle die Frage noch einmal und"
            " melde die neue Antwort.",
        )
    if _is_htmx(request):
        return _html("report_fragment.html")
    return _html("report.html", 200, **_frame(services))


@router.get("/search")
def search(
    request: Request, q: str | None = None, retriever: Retriever = Retriever.HYBRID
) -> Response:
    """Search without the language model (US-07)."""
    services = _services(request)
    documents = _documents(services)
    query = (q or "").strip()
    most = services.settings.max_question_chars
    is_valid = _MIN_QUERY_CHARS <= len(query) <= most and _is_storable(query)
    hits = None
    if is_valid:
        found = services.search.search(query, retriever)[:_MAX_HITS]
        sections = services.documents.get_sections([hit.section_id for hit in found])
        hits = retrieval_hits(found, {s.section_id: s for s in sections}, documents)
    is_rejected = q is not None and not is_valid
    return _html(
        "search.html",
        422 if is_rejected else 200,
        **_frame(services, documents),
        query=query,
        retriever=retriever,
        modes=_SEARCH_MODES,
        error=f"Bitte gib {_MIN_QUERY_CHARS} bis {most} Zeichen ein." if is_rejected else None,
        hits=hits,
    )


@router.get("/sections/{section_id}")
def section(request: Request, section_id: str) -> Response:
    services = _services(request)
    found = services.documents.get_sections([section_id]) if _is_storable(section_id) else []
    if not found:
        return html_error(
            request,
            404,
            "Abschnitt nicht gefunden",
            "Diesen Abschnitt gibt es in den Dokumenten nicht. Vielleicht ist der Link veraltet.",
        )
    documents = _documents(services)
    document = next((d for d in documents if d.info.doc_key == doc_key_of(section_id)), None)
    terms = services.catalog.terms()
    related = services.documents.get_sections(related_ids(found[0], terms))
    view = section_view(found[0], document, terms, {s.section_id: s for s in related})
    if _is_htmx(request):
        return _html("section_fragment.html", view=view)
    return _html("section.html", 200, view=view, **_frame(services, documents))


@router.get("/impressum")
@router.get("/datenschutz")
@router.get("/nutzungshinweise")
def legal(request: Request) -> Response:
    services = _services(request)
    name = request.url.path.strip("/")
    return _html(
        "legal.html",
        200,
        **_frame(services),
        title=PAGES[name],
        page=legal_page(name, services.settings),
    )


def html_error(request: Request, status: int, title: str, detail: str) -> Response:
    """Answer an error with a page, or with a fragment for HTMX.

    It uses no service, because it must also work when the database is down.
    """
    if status >= 500:
        title, detail = "Störung", "Der Dienst ist gerade gestört."
        if request_id := _request_id(request):
            detail += f" Anfragekennung: {request_id}"
    template = "error_fragment.html" if _is_htmx(request) else "error.html"
    return _html(template, status, title=title, detail=detail, documents=(), newer_version_url=None)


def _ask_page(
    request: Request,
    question: str = "",
    *,
    error: str | None = None,
    view: AnswerView | None = None,
) -> Response:
    services = _services(request)
    return _html(
        "ask.html",
        422 if error else 200,
        **_controls(services, question, error=error, topics_open=view is None),
        view=view,
        request_id=_request_id(request),
        examples=services.catalog.examples(),
        **_frame(services),
        may_sleep=services.settings.env in {Environment.STAGING, Environment.PRODUCTION},
    )


def _rejected(request: Request, question: str, error: str) -> Response:
    """Show the message at the input field and keep what was typed."""
    if not _is_htmx(request):
        return _ask_page(request, question, error=error)
    response = _html(
        "controls.html",
        422,
        **_controls(_services(request), question, error=error, topics_open=True),
    )
    response.headers["HX-Retarget"] = "#controls"
    response.headers["HX-Reswap"] = "outerHTML"
    return response


def _controls(
    services: Services, question: str, *, topics_open: bool, error: str | None = None
) -> dict[str, object]:
    return {
        "question": question.strip(),
        "beta_notice": beta_notice(services.settings),
        "error": error,
        "topics": services.catalog.topics(),
        "topics_open": topics_open,
    }


def _html(template: str, status: int = 200, **context: object) -> HTMLResponse:
    # The same address gives a page or a fragment; without `Vary` the back button of a
    # browser may show a stored fragment as the page.
    return HTMLResponse(render(template, **context), status, headers={"Vary": "HX-Request"})


def _is_storable(text: str) -> bool:
    """PostgreSQL rejects this character with an error instead of finding nothing."""
    return "\0" not in text


def _services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _add_to_log(request: Request, **fields: object) -> None:
    """The middleware of the API writes these into the log line. Never the question."""
    log = getattr(request.state, "log", None)
    if log is not None:
        log.update(fields)


def _is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _is_cross_site(request: Request) -> bool:
    """Sent by a form on another website.

    It would spend the daily quota or store reports from the addresses of its visitors. All
    current browsers send this header, and no page can change it.
    """
    return request.headers.get("Sec-Fetch-Site") == "cross-site"


def _documents(services: Services) -> list[StoredDocument]:
    return services.documents.list_documents(include_inactive=True)


def _frame(services: Services, documents: list[StoredDocument] | None = None) -> dict[str, object]:
    """What the header of every page needs."""
    documents = _documents(services) if documents is None else documents
    return {
        "documents": [document for document in documents if document.is_active],
        "newer_version_url": services.settings.newer_version_url,
    }
