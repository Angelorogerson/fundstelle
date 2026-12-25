"""The OpenAPI file matches the service.

Quick part of T-A-12: arbitrary input never leads to a 500, and every answer has a status
and a content type that the file documents. `tests/contract` does the same with Schemathesis,
which has a dependency group and a CI job of its own.
"""

import json
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from tests.api.standins import SECTIONS

PATHS = {
    "/api/v1/ask": "post",
    "/api/v1/topics": "get",
    "/api/v1/search": "get",
    "/api/v1/documents": "get",
    "/api/v1/sections/{section_id}": "get",
    "/api/v1/reports": "post",
    "/health": "get",
    "/ready": "get",
}
JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
    lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner),
    max_leaves=5,
)
BODY = st.fixed_dictionaries({}, optional={"question": JSON | st.text(min_size=8), "topic": JSON})
quick = hypothesis_settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


@pytest.fixture
def spec(client: TestClient) -> dict[str, dict]:
    return client.get("/openapi.json").json()


def test_all_endpoints_are_described(spec: dict[str, dict]) -> None:
    assert {path: next(iter(item)) for path, item in spec["paths"].items()} == PATHS


def test_problems_are_described(spec: dict[str, dict]) -> None:
    responses = spec["paths"]["/api/v1/ask"]["post"]["responses"]
    assert set(responses) == {"200", "413", "415", "422", "429", "500", "503"}
    for path, method in PATHS.items():
        for status, response in spec["paths"][path][method]["responses"].items():
            if status == "202":
                assert "content" not in response
                continue
            expected = "application/json" if status == "200" else "application/problem+json"
            assert list(response["content"]) == [expected]
    assert "HTTPValidationError" not in spec["components"]["schemas"]


def check(spec: dict[str, dict], path: str, response: object) -> None:
    documented = spec["paths"][path][PATHS[path]]["responses"][str(response.status_code)]
    assert response.status_code != 500
    if response.status_code == 202:
        assert response.content == b""
        return
    assert response.headers["content-type"] in documented["content"]


@quick
@given(body=BODY | JSON)
def test_any_body(client: TestClient, spec: dict[str, dict], body: object) -> None:
    content = json.dumps(body).encode()  # keeps NaN and lone surrogates
    headers = {"Content-Type": "application/json"}
    check(spec, "/api/v1/ask", client.post("/api/v1/ask", content=content, headers=headers))


@quick
@given(
    body=JSON
    | st.fixed_dictionaries(
        {"request_id": st.just("c0ffee12") | st.text(), "reason": st.just("wrong") | JSON},
        optional={"comment": JSON},
    )
)
def test_any_report(client: TestClient, spec: dict[str, dict], body: object) -> None:
    content = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    check(spec, "/api/v1/reports", client.post("/api/v1/reports", content=content, headers=headers))


@quick
@given(q=st.text(), retriever=st.sampled_from(["hybrid", "x"]), limit=st.integers() | st.text())
def test_any_search(
    client: TestClient, spec: dict[str, dict], q: str, retriever: str, limit: object
) -> None:
    params = {"q": q, "retriever": retriever, "limit": limit}
    check(spec, "/api/v1/search", client.get("/api/v1/search", params=params))


@quick
@given(section_id=st.binary(min_size=1) | st.sampled_from([s.section_id for s in SECTIONS]))
def test_any_section(client: TestClient, spec: dict[str, dict], section_id: bytes | str) -> None:
    raw = section_id.encode() if isinstance(section_id, str) else section_id
    encoded = "".join(f"%{byte:02X}" for byte in raw if byte not in b"/.")
    response = client.get(f"/api/v1/sections/x{encoded}")
    check(spec, "/api/v1/sections/{section_id}", response)


def test_file_is_the_same_with_other_services(make_app: Callable[..., FastAPI]) -> None:
    assert make_app().openapi() == make_app(catalog=None).openapi()
