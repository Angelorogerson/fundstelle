"""T-S-04 and other hostile requests to the pages."""

import gzip
from time import perf_counter
from typing import Any

import httpx
import pytest

from tests.web.stand_ins import HTMX, QUESTION, Site

FORM = {"Content-Type": "application/x-www-form-urlencoded"}


@pytest.fixture(scope="module")
def site() -> Site:
    """Warm: the first page also compiles the templates."""
    site = Site(rate_limit_per_min=1000)
    site.get("/")
    return site


@pytest.fixture(autouse=True)
def forget_calls(site: Site) -> None:
    site.asked.calls.clear()
    site.searched.calls.clear()


def answered_quickly(site: Site, method: str, path: str, **options: Any) -> httpx.Response:
    """The second try counts if the computer was busy during the first."""
    for _ in range(2):
        started = perf_counter()
        response = site.client.request(method, path, **options)
        if perf_counter() - started < 1:
            return response
    raise AssertionError("slower than one second")


def multipart(charset: str, value: bytes) -> dict[str, Any]:
    head = b'--b\r\nContent-Disposition: form-data; name="question"\r\n\r\n'
    kind = f"multipart/form-data; boundary=b; charset={charset}"
    return {"content": head + value + b"\r\n--b--\r\n", "headers": {"Content-Type": kind}}


@pytest.mark.parametrize("headers", [{}, HTMX], ids=["page", "fragment"])
@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"question=" + b"x" * 501, 422),
        (b"question=" + b"x" * 60_000, 422),
        (b"question=" + b"x" * 70_000, 413),
        (b"question=Wie%20oft%00%20bitte", 422),
        (b"question=Wie%20oft%20bitte&topic=%00", 200),
        (bytes(range(256)) * 200, 422),
        (b"&".join(b"a%d=1" % number for number in range(6000)), 422),
        (b"question[]=Wie%20oft%20bitte", 422),
        (b"", 422),
    ],
    ids=lambda value: None if isinstance(value, bytes) else str(value),
)
def test_hostile_form(  # T-S-04
    site: Site, body: bytes, status: int, headers: dict[str, str]
) -> None:
    response = answered_quickly(site, "POST", "/ask", content=body, headers=FORM | headers)
    assert response.status_code == status
    assert response.headers["content-type"] == "text/html; charset=utf-8"


@pytest.mark.parametrize("query", ["x" * 501, "x" * 60_000, "Frist%00", "%00" * 100])
def test_hostile_query(site: Site, query: str) -> None:  # T-S-04
    response = answered_quickly(site, "GET", f"/search?q={query}")
    assert response.status_code == 422
    assert site.searched.calls == []


@pytest.mark.parametrize(
    "form",
    [
        {"content": b"question=%ff%fe%80 Wie oft bitte", "headers": FORM},
        {"content": b"question=\xff\xfe\x80 Wie oft bitte", "headers": FORM},
        {"content": b"question=%ED%A0%80 Wie oft bitte", "headers": FORM},
        multipart("unicode_escape", rb"\ud800 Wie oft bitte"),
        multipart("utf-7", b"+2AA- Wie oft bitte"),
        multipart("no-such-charset", b"\xff Wie oft bitte"),
        multipart("punycode", b"a-" + b"99a" * 100),
    ],
)
def test_wrong_encoding(site: Site, form: dict[str, Any]) -> None:  # T-S-04
    """Half a surrogate pair in the page would be an error while sending it."""
    response = answered_quickly(site, "POST", "/ask", **form)
    assert response.status_code == 200
    [call] = site.asked.calls
    call["question"].encode()


@pytest.mark.parametrize(
    "form",
    [
        {"files": {"question": ("x.txt", b"Wie oft bitte?")}},
        {"content": b"x", "headers": {"Content-Type": "multipart/form-data"}},
        {"content": b"--b\r\nx", "headers": {"Content-Type": "multipart/form-data; boundary=b"}},
        {"json": {"question": QUESTION}},
        {
            "content": gzip.compress(b"question=" + b"x" * 30_000_000),
            "headers": FORM | {"Content-Encoding": "gzip"},
        },
    ],
    ids=["file", "no boundary", "broken", "json", "compressed"],
)
def test_not_a_form(site: Site, form: dict[str, Any]) -> None:
    assert site.client.post("/ask", **form).status_code == 422
    assert not [call for call in site.asked.calls if call["question"]]


def test_the_checked_value_is_the_used_one(site: Site) -> None:
    long = "x" * 501
    body = f"question={long}&question=Wie oft bitte?"
    path = f"/ask?question={long}"
    assert site.client.post(path, content=body, headers=FORM).status_code == 200
    assert site.asked.calls[-1]["question"] == "Wie oft bitte?"
    site.get(f"/search?q={long}&q=Frist")
    site.get(f"/search?q=Frist&q={long}", status=422)
    assert [query for query, _ in site.searched.calls] == ["Frist"]
