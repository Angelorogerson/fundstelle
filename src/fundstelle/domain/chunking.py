"""Split the structure into citable sections with stable ids (FR-CH-04, 05, 07, 11, 13)."""

import re
from collections.abc import Iterable, Sequence

from fundstelle.domain.models import Block, Section
from fundstelle.domain.references import extract_references

Span = tuple[int, int]

_SENTENCE_END = re.compile(r"(?<=\.)\s+(?=[A-ZÄÖÜ])")
_NAIVE_LENGTH = 800
_NAIVE_OVERLAP = 100


def chunk_blocks(
    blocks: Sequence[Block], doc_key: str, short_title: str, max_chars: int
) -> list[Section]:
    """Return one section per block, or numbered parts if a block is too long."""
    sections: list[Section] = []
    known = {_section_of(block.path) for block in blocks}
    for block in blocks:
        spans = split_spans(block.text, max_chars)
        for part, (start, end) in enumerate(spans, 1):
            divided = len(spans) > 1
            text = block.text[start:end]
            path = f"{block.path}~{part}" if divided else block.path
            label = f"{block.label} (Teil {part})" if divided else block.label
            heading_path = _heading_path(short_title, block, part if divided else None)
            sections.append(
                Section(
                    section_id=f"{doc_key}:{path}",
                    path=path,
                    label=label,
                    heading_path=heading_path,
                    position=len(sections) + 1,
                    page_from=block.page_at(start),
                    page_to=block.page_at(end - 1),
                    text=text,
                    search_text=f"{heading_path}\n{text}",
                    # A number this document does not have belongs to a law named elsewhere.
                    refs=tuple(r for r in extract_references(text) if _section_of(r) in known),
                )
            )
    return sections


def _section_of(path: str) -> str:
    return path.partition(".")[0]


def _heading_path(short_title: str, block: Block, part: int | None) -> str:
    steps = [short_title, block.heading]
    paragraph = block.label.partition(" Abs. ")[2]
    details = [f"Abs. {paragraph}"] if paragraph else []
    if part is not None:
        details.append(f"Teil {part}")
    if details:
        steps.append(", ".join(details))
    return " > ".join(steps)


def split_spans(text: str, max_chars: int) -> list[Span]:
    """Cut at list items, then at sentences, then at spaces; fill parts greedily."""
    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    parts: list[Span] = []
    for start, end in _units(text, max_chars):
        if parts and end - parts[-1][0] <= max_chars:
            parts[-1] = (parts[-1][0], end)
        else:
            parts.append((start, end))
    return parts


def _units(text: str, max_chars: int) -> Iterable[Span]:
    for item in _split(text, (0, len(text)), re.compile(r"\n+")):
        if item[1] - item[0] <= max_chars:
            yield item
            continue
        for sentence in _split(text, item, _SENTENCE_END):
            yield from _hard_split(text, sentence, max_chars)


def _split(text: str, span: Span, separator: re.Pattern[str]) -> Iterable[Span]:
    start, end = span
    for match in separator.finditer(text, start, end):
        if match.start() > start:
            yield start, match.start()
        start = match.end()
    if end > start:
        yield start, end


def _hard_split(text: str, span: Span, max_chars: int) -> Iterable[Span]:
    start, end = span
    while end - start > max_chars:
        space = text.rfind(" ", start + 1, start + max_chars + 1)
        cut = space if space != -1 else start + max_chars
        yield start, cut
        start = cut
        while start < end and text[start] == " ":
            start += 1
    if end > start:
        yield start, end


def plain_text(sections: Sequence[Section]) -> str:
    """The document as running text, with every heading once."""
    lines: list[str] = []
    last = ""
    for section in sections:
        heading = section.heading_path.split(" > ")[1]
        if heading != last:
            lines.append(heading)
            last = heading
        lines.append(section.text)
    return "\n".join(lines)


def chunk_naively(text: str, doc_key: str) -> list[Section]:
    """Fixed windows without structure, only for comparison in the evaluation."""
    sections: list[Section] = []
    start = 0
    while start < len(text):
        window = text[start : start + _NAIVE_LENGTH]
        path = f"naive~{len(sections) + 1}"
        sections.append(
            Section(
                section_id=f"{doc_key}:{path}",
                path=path,
                label=path,
                heading_path=path,
                position=len(sections) + 1,
                page_from=0,
                page_to=0,
                text=window,
                search_text=window,
                refs=(),
            )
        )
        if start + _NAIVE_LENGTH >= len(text):
            break
        start += _NAIVE_LENGTH - _NAIVE_OVERLAP
    return sections


def naive_chunk_matches(chunk: str, expected: str) -> bool:
    """A naive chunk counts as a hit if it holds at least half of the expected text."""
    size = (len(expected) + 1) // 2
    return size > 0 and any(
        expected[start : start + size] in chunk for start in range(len(expected) - size + 1)
    )
