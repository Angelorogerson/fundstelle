"""Legal pages: nobody can publish a draft by accident (12, AP-7.12)."""

from pathlib import Path

import pytest

from fundstelle.config import ConfigurationError, Settings
from fundstelle.web import legal
from tests.web.stand_ins import Site

DRAFT_NOTE = "Dieser Text ist noch nicht freigegeben."
OPERATOR = {
    "operator_name": "Erika Mustermann",
    "operator_address": "Musterweg 1, 12345 Musterstadt",
    "operator_email": "post@example.org",
}
APPROVED = """**Impressum**

Verantwortlich:

- `<Name>`
- `<Anschrift>`
- E-Mail: `<E-Mail>`

**Hinweis**

Kein Angebot der htw saar.
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in legal.PAGES:
        (tmp_path / f"{name}.md").write_text(APPROVED, encoding="utf-8")
    monkeypatch.setattr(legal, "_FOLDER", tmp_path)
    return tmp_path


def production(**settings: object) -> Settings:
    return Settings(_env_file=None, env="production", **settings)


@pytest.mark.parametrize("name", legal.PAGES)
def test_page_is_linked_and_shown_without_internal_notes(name: str) -> None:
    site = Site()
    assert site.get("/").one("footer").one("a", href=f"/{name}").text == legal.PAGES[name]
    page = site.get(f"/{name}")
    article = page.one("article")
    assert len(article.all("h2")) == 1
    assert "Vor der Freigabe" not in article.text
    assert "Rechtsberatung. Diese Zeile" not in article.text
    assert "**" not in article.text


def test_operator_comes_from_the_settings(folder: Path) -> None:
    page = Site(**OPERATOR).get("/impressum")
    assert [item.text for item in page.one("article").all("li")] == [
        "Erika Mustermann",
        "Musterweg 1, 12345 Musterstadt",
        "E-Mail: post@example.org",
    ]
    assert page.one("article").one("a").attrs["href"] == "mailto:post@example.org"
    assert [heading.text for heading in page.one("article").all("h3")] == ["Hinweis"]
    assert DRAFT_NOTE not in page.text


def test_missing_operator_makes_it_a_draft(folder: Path) -> None:
    assert DRAFT_NOTE in Site().get("/impressum").text


def test_markup_in_a_text_is_not_executed(folder: Path) -> None:
    text = APPROVED + "\n<script>alert(1)</script> [x](javascript:alert(1))\n"
    (folder / "impressum.md").write_text(text, encoding="utf-8")
    html = Site(**OPERATOR).client.get("/impressum").text
    assert "<script>alert" not in html
    assert 'href="javascript' not in html


def test_production_refuses_drafts_and_open_placeholders(folder: Path) -> None:
    legal.check_legal_pages(production(**OPERATOR))
    with pytest.raises(ConfigurationError, match="in impressum.md fehlt: Anschrift"):
        legal.check_legal_pages(production(**OPERATOR | {"operator_address": ""}))
    (folder / "datenschutz.md").write_text(f"Entwurf zur Freigabe\n\n{APPROVED}", "utf-8")
    with pytest.raises(ConfigurationError, match="datenschutz.md ist noch ein Entwurf"):
        legal.check_legal_pages(production(**OPERATOR))
    legal.check_legal_pages(Settings(_env_file=None, env="staging"))


def test_texts_in_the_repository_can_be_read() -> None:
    """They are drafts today. When they are approved, no placeholder may be left."""
    for name in legal.PAGES:
        page = legal.legal_page(name, Settings(_env_file=None, **OPERATOR))
        assert page.is_draft or not page.placeholders
