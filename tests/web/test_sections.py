"""The view of one section (09, section 5)."""

from tests.web import stand_ins
from tests.web.stand_ins import HTMX, Site

URL = "/sections/rpo-2026:%C2%A723.1"


def test_section_has_its_own_page() -> None:
    page = Site().get(URL)
    assert page.one("title").text == "§ 23 Abs. 1 – Fundstelle"
    assert page.by_id("section-title").text == "RPO > § 23 Überschrift > Abs."
    assert (
        "Rahmenprüfungsordnung der htw saar · Fassung vom 14.07.2026 · Gültig ab 01.10.2026"
        " · Seite 9" in page.text
    )
    assert "Diese Fassung ist nicht mehr aktiv." not in page.text
    assert page.one("a", href="https://example.org/rpo.pdf").text == "Amtliche Bekanntmachung"


def test_text_is_shown_unchanged() -> None:
    """Line breaks included, because lists of the regulations depend on them."""
    assert Site().get(URL).one("blockquote").raw_text == stand_ins.SECTIONS[0].text


def test_section_sign_may_be_unencoded() -> None:
    assert Site().get("/sections/rpo-2026:§23.1").has_id("section-title")


def test_terms_are_explained() -> None:
    page = Site().get(URL)
    button = page.one("blockquote").one("button")
    assert button.text == "Fehlversuch"
    explanation = page.by_id(button.attrs["popovertarget"])
    assert explanation.one("a", href=URL).text == "RPO, § 23 Abs. 1"


def test_references_are_links_if_the_section_exists() -> None:
    page = Site().get(URL)
    assert "Verweist auf:" in page.text
    link = page.by_class("references")[0].one("a")
    # A whole section is stored in parts, the link leads to the first one.
    assert (link.text, link.attrs["href"]) == ("§ 28", "/sections/rpo-2026:%C2%A728.1~1")


def test_reference_without_a_target_is_plain_text(monkeypatch) -> None:
    section = stand_ins.section("§23.1", "§ 23 Abs. 1", "Text", ("§99.2",))
    monkeypatch.setattr(stand_ins, "SECTIONS", (section,))
    references = Site().get(URL).by_class("references")[0]
    assert references.text == "§ 99 Abs. 2"
    assert not references.all("a")


def test_links_replace_the_view_only_below_an_answer() -> None:
    page = Site().get(URL)
    assert not [element for element in page.one("main").walk() if "hx-get" in element.attrs]
    fragment = Site().get(URL, headers=HTMX)
    assert not fragment.all("html")
    assert "autofocus" in fragment.by_id("section-title").attrs
    assert fragment.by_class("references")[0].one("a").attrs["hx-get"]
    links = [link.text for link in fragment.by_class("section-links")[0].all("a")]
    assert links == ["Amtliche Bekanntmachung", "Abschnitt als eigene Seite", "Zurück zur Antwort"]


def test_inactive_version_is_marked() -> None:
    page = Site().get("/sections/rpo-2022:%C2%A723.1")
    assert "Diese Fassung ist nicht mehr aktiv." in page.text
    assert "Fassung vom 09.11.2022" in page.text


def test_unknown_section() -> None:
    page = Site().get("/sections/rpo-2026:%C2%A799", status=404)
    assert page.one("main").one("h2").text == "Abschnitt nicht gefunden"
    assert not Site().get("/sections/x", status=404, headers=HTMX).all("html")


def test_binary_id_never_reaches_the_database(monkeypatch) -> None:
    monkeypatch.setattr(stand_ins.StandInDocuments, "get_sections", None)
    Site().get("/sections/rpo-2026:%00", status=404)


def test_section_text_is_escaped(monkeypatch) -> None:
    text = "<script>alert(1)</script>"
    monkeypatch.setattr(stand_ins, "SECTIONS", (stand_ins.section("§23.1", "§ 23", text),))
    assert Site().get(URL).one("blockquote").text == text
    assert text not in Site().client.get(URL).text
