"""T-S-05: hostile text in every field of every page stays text.

The check in a real browser is a test of its own in `tests/e2e`.
"""

from dataclasses import fields, is_dataclass, replace
from enum import Enum
from typing import Any

import pytest

from fundstelle.domain.answer import AbstainReason, Answer, ErrorCode
from tests.web import stand_ins
from tests.web.page import read_page
from tests.web.stand_ins import ANSWERED, HTMX, SECTIONS, Site, abstained, failed

ATTACK = "</script></title></textarea>\"'><b onclick=alert(1)>&lt;{{7*7}}{% raw %}"


def poisoned(value: Any, keep: frozenset[str] = frozenset()) -> Any:
    """The same object with the attack behind every text, except in the fields `keep`."""
    if isinstance(value, Enum):
        return value
    if isinstance(value, str):
        return value + ATTACK
    if isinstance(value, tuple):
        return tuple(poisoned(item, keep) for item in value)
    if is_dataclass(value) and not isinstance(value, type):
        changes = {
            field.name: poisoned(getattr(value, field.name), keep)
            for field in fields(value)
            if field.name not in keep
        }
        return replace(value, **changes)
    return value


# Keys are looked up. Addresses are checked when the curated files are loaded.
KEYS = frozenset({"key", "doc_key", "doc_type", "section_id", "source_section_id"})
KEYS |= {"url", "source_url", "refs"}


@pytest.fixture
def poisoned_site(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Documents, sections and curated texts are hostile as well."""
    for name in ("RPO", "OLD_RPO", "TOPICS", "TERMS", "SECTIONS", "EXAMPLES"):
        monkeypatch.setattr(stand_ins, name, poisoned(getattr(stand_ins, name), KEYS))
    return lambda answer: Site(poisoned(answer, KEYS), rate_limit_per_min=1000)


def assert_harmless(html: str) -> None:
    page = read_page(html)
    assert not page.all("b")
    assert not [element for element in page.walk() if "onclick" in element.attrs]
    shown = page.raw_text + "".join(
        value for element in page.walk() for value in element.attrs.values()
    )
    assert "{{7*7}}{% raw %}" in shown
    assert "&lt;{{7*7}}" in shown, "escaped only once or not at all"


@pytest.mark.parametrize("headers", [{}, HTMX], ids=["page", "fragment"])
@pytest.mark.parametrize(
    "answer",
    [
        ANSWERED,
        *(abstained(reason) for reason in AbstainReason),
        *(failed(code) for code in ErrorCode),
    ],
    ids=lambda answer: str(answer.abstain_reason or answer.error_code or answer.status),
)
def test_answers(poisoned_site: Any, answer: Answer, headers: dict[str, str]) -> None:
    site = poisoned_site(answer)
    response = site.client.post("/ask", data={"question": f"Frage {ATTACK}"}, headers=headers)
    assert response.status_code == 200
    assert_harmless(response.text)


@pytest.mark.parametrize("headers", [{}, HTMX], ids=["page", "fragment"])
def test_other_pages(poisoned_site: Any, headers: dict[str, str]) -> None:
    client = poisoned_site(ANSWERED).client
    for response in (
        client.get("/", headers=headers),
        client.get("/search", params={"q": ATTACK}, headers=headers),
        client.get("/search", params={"q": ATTACK * 20}, headers=headers),
        client.post("/ask", data={"question": ATTACK * 20}, headers=headers),
        client.get("/sections/" + SECTIONS[0].section_id, headers=headers),
    ):
        assert_harmless(response.text)


@pytest.mark.parametrize(
    "path", [f"/{ATTACK}", f"/sections/{ATTACK}", f"/search?retriever={ATTACK}"]
)
def test_error_pages_do_not_repeat_the_address(path: str) -> None:
    response = Site().client.get(path)
    assert response.status_code in {404, 422}
    assert "onclick" not in response.text
    read_page(response.text)


def test_section_id_in_a_link() -> None:
    """Ids come from the ingest. The path of a link holds them encoded."""
    hostile = replace(ANSWERED.citations[0], section_id=f'rpo-2026:"{ATTACK}/../../x')
    site = Site(replace(ANSWERED, citations=(hostile, hostile)))
    for element in site.ask().walk():
        assert "onclick" not in element.attrs
        if element.attrs.get("href", "").startswith("/sections/rpo-2026:%22"):
            assert "/" not in element.attrs["href"].removeprefix("/sections/")
