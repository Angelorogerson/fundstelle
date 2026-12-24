"""Detect sections (§) and their paragraphs in cleaned lines (FR-CH-01 to 06, 10)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from fundstelle.domain.models import Annex, Block, Line, Structure
from fundstelle.domain.references import names_other_law

_SECTION = re.compile(r"^§ ?(?P<number>\d+)(?P<letter>[a-z]?)(?=\s|$)\s*(?P<title>.*)$")
_REFERENCE_DETAIL = re.compile(r"^(?:Abs\.|Absatz|Satz|S\.|Nummer|Nr\.)(?:\s|$)")
_PARAGRAPH = re.compile(r"^\((?P<number>\d+)\)(?:\s+|$)(?P<text>.*)$")
_GROUP = re.compile(
    r"^(?:Abschnitt|Teil|Kapitel) (?:[IVX]+|\d+)\b[.:]?(?: ?[-–:] ?.*| [A-ZÄÖÜ].*)?$"
)
_ANNEX = re.compile(r"^(?:Anlage|Anhang) \d+\b")
_OMITTED = re.compile(r"^\((?:weggefallen|aufgehoben|gestrichen)\)\.?$")
_NUMBER_ITEM = re.compile(r"^(\d{1,2})\. ?\S")
_LETTER_ITEM = re.compile(r"^([a-z])\) ?\S")
_MAX_TITLE_LINES = 3


@dataclass
class _Draft:
    path: str
    label: str
    heading: str
    lines: list[Line] = field(default_factory=list)

    def build(self) -> Block | None:
        text = ""
        marks: list[tuple[int, int]] = []
        last_number, last_letter = 0, "`"
        for line in self.lines:
            separator = " "
            if (item := _NUMBER_ITEM.match(line.text)) and int(item[1]) == last_number + 1:
                last_number, last_letter, separator = last_number + 1, "`", "\n"
            elif (item := _LETTER_ITEM.match(line.text)) and ord(item[1]) == ord(last_letter) + 1:
                last_letter, separator = item[1], "\n"
            text += (separator if text else "") + line.text
            if not marks or marks[-1][1] != line.page:
                marks.append((len(text) - len(line.text), line.page))
        return Block(self.path, self.label, self.heading, text, tuple(marks)) if text else None


def detect_structure(lines: Sequence[Line]) -> Structure:
    lines = _without_group_headings(lines)
    starts = [i for i in range(len(lines)) if _is_section_start(lines, i)]
    first = starts[0] if starts else len(lines)
    end, annexes = _find_annexes(lines, starts)
    drafts = [_Draft("praeambel", "Präambel", "Präambel", _filled(lines[:first]))]
    omitted: list[str] = []
    warnings: list[str] = []
    numbers: list[str] = []
    previous = (0, "")

    for start, stop in zip(starts, [*starts[1:], end], strict=False):
        match = _SECTION.match(lines[start].text)
        assert match is not None
        number = match["number"] + match["letter"]
        order = (int(match["number"]), match["letter"])
        if order <= previous:
            warnings.append(f"§ {number}: Nummer steigt nicht (nach § {previous[0]}{previous[1]})")
        previous = order
        numbers.append(f"§{number}")
        title, body = _split_title(match["title"], lines[start + 1 : stop])
        heading = f"§ {number} {title}".strip()
        drafts += _paragraphs(number, heading, body, warnings)

    blocks: list[Block] = []
    for draft in drafts:
        block = draft.build()
        if block is None:
            if "." in draft.path and not draft.path.endswith(".0"):
                warnings.append(f"{draft.label}: kein Text")
        elif _OMITTED.match(block.text):
            omitted.append(draft.path)
        else:
            blocks.append(block)
    body_chars = sum(
        count_characters(line.text)
        for draft in drafts[1:]
        if draft.path not in omitted
        for line in draft.lines
    )
    return Structure(
        tuple(blocks), tuple(numbers), tuple(omitted), annexes, tuple(warnings), body_chars
    )


def count_characters(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def _filled(lines: Sequence[Line]) -> list[Line]:
    return [line for line in lines if line.text]


def _next_filled(lines: Sequence[Line], i: int) -> str:
    return next((line.text for line in lines[i + 1 :] if line.text), "")


def _is_section_start(lines: Sequence[Line], i: int) -> bool:
    """A wrapped reference may also open a line: "§ 28 Absatz 7." or "§ 64 SHSG"."""
    text = lines[i].text
    match = _SECTION.match(text)
    if match is None:
        return False
    title = match["title"]
    if not title:
        following = _next_filled(lines, i)
        return bool(following) and (following[0].isupper() or following.startswith("("))
    if _REFERENCE_DETAIL.match(title) or names_other_law(text, match.start("title") - 1):
        return False
    return title[0].isupper() or title.startswith("(")


def _without_group_headings(lines: Sequence[Line]) -> list[Line]:
    """Drop headings such as "Abschnitt II - Prüfungsorgane" that group sections."""
    return [
        line
        for i, line in enumerate(lines)
        if not (_GROUP.match(line.text) and _next_filled(lines, i).startswith("§"))
    ]


def _find_annexes(lines: Sequence[Line], starts: Sequence[int]) -> tuple[int, tuple[Annex, ...]]:
    if not starts:
        return len(lines), ()
    found = [i for i in range(starts[-1], len(lines)) if _ANNEX.match(lines[i].text)]
    # A wrapped reference ("siehe\nAnlage 1.") continues a sentence; a heading does not.
    found = [i for i in found if not lines[i].text.endswith((".", ",", ";"))]
    if not found:
        return len(lines), ()
    stops = [*found[1:], len(lines)]
    annexes = tuple(
        Annex(lines[i].text, lines[i].page, lines[stop - 1].page)
        for i, stop in zip(found, stops, strict=True)
    )
    return found[0], annexes


def _split_title(title: str, body: Sequence[Line]) -> tuple[str, Sequence[Line]]:
    """The title is on the line of the § or in the lines below it.

    Several lines belong to it only if a blank line or a paragraph ends them early,
    because without such an end the text itself may already have started.
    """
    if title:
        return title, body
    start = next((i for i, line in enumerate(body) if line.text), len(body))
    if start == len(body) or _PARAGRAPH.match(body[start].text):
        return "", body
    end = start
    while end < len(body) and body[end].text and not _PARAGRAPH.match(body[end].text):
        end += 1
    if end - start > _MAX_TITLE_LINES or end == len(body):
        end = start + 1
    return " ".join(line.text for line in body[start:end]), body[end:]


def _paragraphs(
    number: str, heading: str, body: Sequence[Line], warnings: list[str]
) -> list[_Draft]:
    intro = _Draft(f"§{number}", f"§ {number}", heading)
    drafts = [intro]
    expected = 1
    for line in body:
        if not line.text:
            continue
        match = _PARAGRAPH.match(line.text)
        if match is None:
            drafts[-1].lines.append(line)
            continue
        found = int(match["number"])
        if found != expected:
            warnings.append(f"§ {number}: Absatz {expected} erwartet, {found} gefunden")
        expected = found + 1
        draft = _Draft(f"§{number}.{found}", f"§ {number} Abs. {found}", heading)
        if match["text"]:
            draft.lines.append(Line(match["text"], line.page))
        drafts.append(draft)
    if len(drafts) > 1:
        intro.path += ".0"
    return drafts
