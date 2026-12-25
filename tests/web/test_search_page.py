"""The page that searches without the language model (US-07)."""

import pytest

from fundstelle.domain.models import Retriever
from tests.web.stand_ins import QUESTION, Site


def test_form_without_a_query() -> None:
    site = Site()
    page = site.get("/search")
    form = page.one("form", method="get", action="/search")
    assert form.one("input", type="search").attrs["name"] == "q"
    assert [option.attrs["value"] for option in form.all("option")] == list(Retriever)
    assert not page.all("table")
    assert site.searched.calls == []


def test_hits_with_their_ranks() -> None:
    site = Site()
    page = site.get("/search", params={"q": f" {QUESTION} ", "retriever": "vector"})
    assert site.searched.calls == [(QUESTION, Retriever.VECTOR)]
    assert page.one("input").attrs["value"] == QUESTION
    selected = [option for option in page.all("option") if "selected" in option.attrs]
    assert [option.attrs["value"] for option in selected] == ["vector"]
    rows = [[cell.text for cell in row.all("td")] for row in page.all("tr")[1:]]
    assert rows[0] == ["1", "RPO, § 23 Abs. 1", "2", "0,081", "1", "0,874", "0,0325"]
    assert page.one("table").all("a")[0].attrs["href"] == "/sections/rpo-2026:%C2%A723.1"
    assert "Im Kontext" not in page.text


def test_at_most_ten_hits() -> None:
    hit = Site().searched.hits[0]
    page = Site(hits=(hit,) * 12).get("/search", params={"q": "Prüfung"})
    assert len(page.all("tr")) == 1 + 10


def test_no_hits() -> None:
    page = Site(hits=()).get("/search", params={"q": "Mensa"})
    assert page.by_id("hits-title").text == "Keine Stellen gefunden"


@pytest.mark.parametrize("query", ["", " a ", "x" * 501, "Prüfung\0"])
def test_invalid_query(query: str) -> None:
    site = Site()
    page = site.get("/search", params={"q": query}, status=422)
    assert page.by_id("query-error").text == "Bitte gib 2 bis 500 Zeichen ein."
    assert site.searched.calls == []


def test_query_is_escaped() -> None:
    attack = '"><script>alert(1)</script>'
    page = Site().get("/search", params={"q": attack})
    assert page.one("input").attrs["value"] == attack
