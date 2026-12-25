"""T-A-12: Schemathesis sends valid and invalid requests for everything in `/openapi.json`.

Every answer must have a status, a content type and a body that the file describes, and
none may be a 500. Run it with: uv run --group contract pytest tests/contract

The services are stand-ins, so this needs neither a database nor a model.
"""

from typing import Any

import schemathesis
from hypothesis import settings as hypothesis_settings
from schemathesis.checks import (
    content_type_conformance,
    not_a_server_error,
    response_headers_conformance,
    response_schema_conformance,
    status_code_conformance,
    unsupported_method,
)
from sqlalchemy.exc import OperationalError

from fundstelle.api.app import create_app
from fundstelle.config import Settings
from fundstelle.web.routes import install
from tests.api.standins import (
    QUESTION,
    SECTIONS,
    FakeAsk,
    FakeDocuments,
    FakeReports,
    FakeSearch,
    services,
)

# Left out are `positive_data_acceptance` and `negative_data_rejection`. The file cannot say
# everything about a question: its limits are settings and count without the space around it,
# and a topic must exist. So some input that fits the file is refused, and some is accepted
# that seems too long.
CONFORMANCE = [
    status_code_conformance,
    content_type_conformance,
    response_headers_conformance,
    response_schema_conformance,
]
GOOD_REQUESTS: dict[str, dict[str, Any]] = {
    "POST /api/v1/ask": {
        "body": {"question": QUESTION, "topic": "failed_exam"},
        "media_type": "application/json",
    },
    "POST /api/v1/reports": {
        "body": {"request_id": "c0ffee12", "reason": "wrong"},
        "media_type": "application/json",
    },
    "GET /api/v1/search": {"query": {"q": "Frist", "retriever": "lexical", "limit": 2}},
    "GET /api/v1/sections/{section_id}": {
        "path_parameters": {"section_id": SECTIONS[2].section_id}
    },
}
"""What the operations need that do not work without parameters."""


def load(error: Exception | None = None, *, examples: int, coverage: bool) -> Any:
    """The schema of the application. With `error`, everything that needs the database fails."""
    config = schemathesis.Config.from_str(f"""
        seed = 1
        suppress-health-check = ["all"]
        [generation]
        mode = "all"
        max-examples = {examples}
        deterministic = true
        database = "none"
        [phases.coverage]
        enabled = {str(coverage).lower()}
    """)
    parts: dict[str, object] = {}
    if error:
        parts = {
            "ask": FakeAsk(error),
            "search": FakeSearch(error),
            "documents": FakeDocuments(error=error),
            "reports": FakeReports(error=error),
        }
    # Otherwise nearly all answers would be a 429.
    settings = Settings(_env_file=None, env="ci", llm_mode="fake", rate_limit_per_min=10**9)
    app = create_app(services(settings=settings, **parts))
    install(app)
    return schemathesis.openapi.from_asgi("/openapi.json", app, config=config)


WORKING = load(examples=60, coverage=True)
ONE_EACH = load(examples=1, coverage=False)
NO_DATABASE = load(OperationalError("", {}, Exception()), examples=10, coverage=False)

tested: set[str] = set()


@WORKING.parametrize()
@hypothesis_settings(deadline=None)
def test_generated_requests(case: schemathesis.Case) -> None:
    tested.add(case.operation.label)
    response = case.call_and_validate(checks=[*CONFORMANCE, not_a_server_error, unsupported_method])
    assert response.status_code != 429


@ONE_EACH.parametrize()
@hypothesis_settings(deadline=None)
def test_good_requests(case: schemathesis.Case) -> None:
    """Chance alone may never find a question that is answered or a section that exists."""
    good = case.operation.Case(**GOOD_REQUESTS.get(case.operation.label, {}))
    response = good.call_and_validate(checks=CONFORMANCE)
    assert response.status_code == (202 if case.operation.path == "/api/v1/reports" else 200)


@NO_DATABASE.parametrize()
@hypothesis_settings(deadline=None)
def test_without_a_database(case: schemathesis.Case) -> None:
    response = case.call_and_validate(checks=CONFORMANCE)
    assert response.status_code != 500


def test_nothing_was_left_out() -> None:
    paths = WORKING.raw_schema["paths"]
    documented = {f"{method.upper()} {path}" for path, item in paths.items() for method in item}
    assert tested == documented
