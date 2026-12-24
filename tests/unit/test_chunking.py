"""T-U-15 to T-U-20 and T-U-60: chunking (FR-CH-04, 05, 07, 11, 13)."""

import re

from hypothesis import given
from hypothesis import strategies as st

from fundstelle.domain.chunking import (
    chunk_blocks,
    chunk_naively,
    naive_chunk_matches,
    split_spans,
)
from fundstelle.domain.models import Block, Line, Section
from fundstelle.domain.structure import detect_structure


def chunk(text: str, max_chars: int = 1200) -> list[Section]:
    structure = detect_structure([Line(line, 1) for line in text.splitlines()])
    return chunk_blocks(structure.blocks, "spo-2023", "Prüfungsordnung", max_chars)


def parts(text: str, max_chars: int) -> list[str]:
    return [text[start:end] for start, end in split_spans(text, max_chars)]


def test_section_without_paragraphs() -> None:  # T-U-15
    assert [s.section_id for s in chunk("§ 15 Titel\nText.")] == ["spo-2023:§15"]


def test_split_at_items() -> None:  # T-U-16
    items = "\n".join(f"{n}. " + "x" * 326 for n in range(1, 7))
    found = chunk(f"§ 8 Titel\n(1) A.\n(2) B.\n(3) {'e' * 70}\n{items}")[2:]
    assert [s.path for s in found] == ["§8.3~1", "§8.3~2"]
    assert re.findall(r"^\d", found[0].text, re.MULTILINE) == ["1", "2", "3"]
    assert re.findall(r"^\d", found[1].text, re.MULTILINE) == ["4", "5", "6"]


def test_split_at_sentence_then_at_space() -> None:  # T-U-17
    assert parts("Erster Satz. Zweiter Satz.", 15) == ["Erster Satz.", "Zweiter Satz."]
    assert parts("eins zwei drei vier", 10) == ["eins zwei", "drei vier"]
    assert parts("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]


def test_heading_path_search_text_and_label() -> None:  # T-U-18
    first = chunk("§ 15 Wiederholung\n(1) A.\n(2) Erster Satz. Zweiter Satz.", 15)[1]
    assert first.label == "§ 15 Abs. 2 (Teil 1)"
    assert first.heading_path == "Prüfungsordnung > § 15 Wiederholung > Abs. 2, Teil 1"
    assert first.text == "Erster Satz."
    assert first.search_text == f"{first.heading_path}\n{first.text}"


def test_ids_are_stable() -> None:  # T-U-19
    text = "§ 1 Titel\n(1) Eins. Zwei. Drei.\n(2) Vier."
    assert chunk(text, 10) == chunk(text, 10)


def test_reference_to_a_missing_section_is_dropped() -> None:
    sections = chunk("§ 1 Titel\nnach § 2 und § 61 Absatz 3\n§ 2 Titel\nText.")
    assert sections[0].refs == ("§2",)


words = st.text(st.sampled_from("abcÄß§().,1 "), min_size=1, max_size=60).filter(str.strip)


@given(st.lists(words, min_size=1, max_size=12), st.integers(5, 80))
def test_split_properties(lines: list[str], max_chars: int) -> None:  # T-U-20
    text = "\n".join(" ".join(line.split()) for line in lines)
    found = parts(text, max_chars)
    assert all(part.strip() for part in found)
    assert all(len(part) <= max_chars for part in found)
    assert re.sub(r"\s", "", "".join(found)) == re.sub(r"\s", "", text)


def test_naive_chunks() -> None:  # T-U-60
    text = "".join(chr(97 + i % 26) for i in range(1997))
    chunks = chunk_naively([Block("§1", "§ 1", "§1", text, ((0, 1),))], "spo-2023")
    assert [c.path for c in chunks] == ["naive~1", "naive~2", "naive~3"]
    assert [len(c.text) for c in chunks] == [800, 800, 600]
    assert chunks[0].text[-100:] == chunks[1].text[:100]


def test_naive_hit_needs_half_of_the_text() -> None:  # T-U-60
    assert naive_chunk_matches("xx abcde", "abcdefghij")
    assert not naive_chunk_matches("xx abcd", "abcdefghij")
