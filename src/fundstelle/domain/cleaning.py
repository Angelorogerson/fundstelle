"""Clean raw page text before the structure is detected (FR-CH-08)."""

import re
from collections import Counter
from collections.abc import Sequence

from fundstelle.domain.models import Line, PageText

_EDGE_LINES = 3
_MIN_PAGES_FOR_HEADERS = 3
_PAGE_NUMBER = re.compile(r"^(?:\d{1,4}|Seite \d+(?: von \d+)?|[-–] ?\d+ ?[-–])$")
_HYPHEN_AT_END = re.compile(r"[A-Za-zÄÖÜäöüß]-$")
_KEEPS_HYPHEN = re.compile(r"^(?:und|oder|bzw\.|sowie)(?=\s|$)")
_TOC_TITLE = re.compile(r"^Inhalts(?:verzeichnis|übersicht)\s*:?$")
# `{3}`, not `{3,}`: the class behind it takes the other dots. Two ways to take them make the
# search take seconds on a long line of dots.
_TOC_ENTRY = re.compile(r"(?:[.…]{3}|…)[.…\s]*\d+$")
_SECTION_START = re.compile(r"^§ ?(\d+[a-z]?)\b")


def clean_pages(pages: Sequence[PageText]) -> list[Line]:
    """Return cleaned lines with their page; blank lines are kept as separators."""
    raw = [[_normalise(line) for line in page.text.splitlines()] for page in pages]
    repeated = _repeated_edge_lines(raw)
    lines = [
        Line(text, page.number)
        for page, texts in zip(pages, raw, strict=True)
        for text in texts
        if not _PAGE_NUMBER.match(text) and _shape(text) not in repeated
    ]
    return _join_hyphenated(_drop_table_of_contents(lines))


def _normalise(line: str) -> str:
    return re.sub(r"\s+", " ", line.replace("\u00ad", "")).strip()


def _shape(line: str) -> str:
    return re.sub(r"\d+", "#", line)


def _repeated_edge_lines(pages: Sequence[Sequence[str]]) -> set[str]:
    if len(pages) < _MIN_PAGES_FOR_HEADERS:
        return set()
    counts: Counter[str] = Counter()
    for page in pages:
        filled = [line for line in page if line]
        edges = {*filled[:_EDGE_LINES], *filled[-_EDGE_LINES:]}
        # A section heading such as "§ 7" may open many pages and is never a header.
        counts.update({_shape(line) for line in edges if not line.startswith("§")})
    return {shape for shape, count in counts.items() if count * 2 >= len(pages)}


def _drop_table_of_contents(lines: list[Line]) -> list[Line]:
    title = next((i for i, line in enumerate(lines) if _TOC_TITLE.match(line.text)), None)
    if title is not None and (end := _end_of_plain_contents(lines, title)) is not None:
        return lines[:title] + lines[end:]
    body = next(
        (
            i
            for i, line in enumerate(lines)
            if _SECTION_START.match(line.text) and not _TOC_ENTRY.search(line.text)
        ),
        len(lines),
    )
    return [
        line
        for i, line in enumerate(lines)
        if i >= body or not (_TOC_ENTRY.search(line.text) or _TOC_TITLE.match(line.text))
    ]


def _end_of_plain_contents(lines: list[Line], title: int) -> int | None:
    """A table without page numbers ends where its first section number appears again."""
    first: str | None = None
    for i in range(title + 1, len(lines)):
        match = _SECTION_START.match(lines[i].text)
        if match is None:
            continue
        if first is None:
            first = match[1]
        elif match[1] == first:
            return i
    return None


def _join_hyphenated(lines: list[Line]) -> list[Line]:
    result: list[Line] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        while _HYPHEN_AT_END.search(line.text):
            following = i
            while following < len(lines) and not lines[following].text:
                following += 1
            if following == len(lines):
                break
            next_line = lines[following]
            crosses_blank = following != i
            if crosses_blank and next_line.page == line.page:
                break
            if _KEEPS_HYPHEN.match(next_line.text) or not next_line.text[0].isalpha():
                break
            stem = line.text[:-1] if next_line.text[0].islower() else line.text
            line = Line(stem + next_line.text, line.page)
            i = following + 1
        result.append(line)
    return result
