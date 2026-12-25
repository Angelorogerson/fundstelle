"""Read a rendered page and check what must hold for every one of them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID = {"br", "hr", "img", "input", "link", "meta"}
ID_REFERENCES = {"aria-describedby", "aria-labelledby", "for", "popovertarget"}


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    children: list[Element | str] = field(default_factory=list)

    def walk(self) -> Iterator[Element]:
        yield self
        for child in self.children:
            if isinstance(child, Element):
                yield from child.walk()

    def all(self, tag: str, **attrs: str) -> list[Element]:
        """Elements of this tag; attributes are named without a trailing underscore."""
        wanted = {name.rstrip("_").replace("_", "-"): value for name, value in attrs.items()}
        return [
            element
            for element in self.walk()
            if element.tag == tag and wanted.items() <= element.attrs.items()
        ]

    def one(self, tag: str, **attrs: str) -> Element:
        found = self.all(tag, **attrs)
        assert len(found) == 1, f"{len(found)} x {tag} {attrs}"
        return found[0]

    def by_id(self, name: str) -> Element:
        found = [element for element in self.walk() if element.attrs.get("id") == name]
        assert len(found) == 1, f"{len(found)} x #{name}"
        return found[0]

    def has_id(self, name: str) -> bool:
        return any(element.attrs.get("id") == name for element in self.walk())

    def by_class(self, name: str) -> list[Element]:
        return [e for e in self.walk() if name in e.attrs.get("class", "").split()]

    @property
    def raw_text(self) -> str:
        return "".join(c if isinstance(c, str) else c.raw_text for c in self.children)

    @property
    def text(self) -> str:
        return " ".join(self.raw_text.split())


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = Element("root", {})
        self._open = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        names = [name for name, _ in attrs]
        assert len(names) == len(set(names)), f"<{tag}> repeats an attribute: {names}"
        element = Element(tag, {name: value or "" for name, value in attrs})
        self._open[-1].children.append(element)
        if tag not in VOID:
            self._open.append(element)

    def handle_endtag(self, tag: str) -> None:
        assert self._open[-1].tag == tag, f"</{tag}> closes <{self._open[-1].tag}>"
        self._open.pop()

    def handle_data(self, data: str) -> None:
        self._open[-1].children.append(data)

    def close(self) -> None:
        super().close()
        assert self._open == [self.root], f"<{self._open[-1].tag}> is not closed"


def read_page(html: str) -> Element:
    parser = _Parser()
    parser.feed(html)
    parser.close()
    check_policy(parser.root)
    check_structure(parser.root)
    return parser.root


def check_policy(root: Element) -> None:
    """The Content-Security-Policy allows own files only and no inline code (12, section 4)."""
    for element in root.walk():
        assert element.tag not in {"style", "iframe", "object", "embed", "base"}
        assert "style" not in element.attrs, element
        assert not [name for name in element.attrs if name.startswith(("on", "hx-on"))], element
        assert not element.attrs.get("href", "").lower().startswith("javascript:"), element
        if element.tag == "script":
            assert element.attrs["src"].startswith("/static/")
            assert element.children == []
        if element.tag == "link":
            assert element.attrs["href"].startswith("/static/")
        assert element.tag != "img" or element.attrs["src"].startswith("/static/")


def check_structure(root: Element) -> None:
    """Ids are unique, references resolve, controls have names, headings skip no level."""
    ids = [element.attrs["id"] for element in root.walk() if "id" in element.attrs]
    assert len(ids) == len(set(ids)), ids
    for element in root.walk():
        for name in ID_REFERENCES & element.attrs.keys():
            assert set(element.attrs[name].split()) <= set(ids), element
        if element.tag in {"a", "button", "summary"}:
            assert element.text, element
        if element.tag in {"input", "select", "textarea"} and element.attrs.get("type") != "hidden":
            assert root.all("label", for_=element.attrs["id"]), element
    if root.all("html"):
        levels = [int(e.tag[1]) for e in root.walk() if e.tag in {"h1", "h2", "h3", "h4"}]
        assert levels[0] == 1 and levels.count(1) == 1
        assert all(b - a <= 1 for a, b in zip(levels, levels[1:], strict=False)), levels
