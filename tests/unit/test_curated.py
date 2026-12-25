"""Sections of a life situation come first (FR-SU-08)."""

from fundstelle.domain.curated import prefer
from fundstelle.domain.models import SearchHit


def hits(*names: str, direct: str = "") -> list[SearchHit]:
    return [
        SearchHit(name, rank, 1 / rank, direct=name == direct) for rank, name in enumerate(names, 1)
    ]


def names(found: list[SearchHit]) -> list[str]:
    assert [hit.rank for hit in found] == list(range(1, len(found) + 1))
    return [hit.section_id for hit in found]


def test_curated_sections_move_up_in_the_order_of_the_search() -> None:
    found = prefer(hits("a", "b", "c", "d"), ["d", "c"], 3)
    assert names(found) == ["c", "d", "a", "b"]
    assert [hit.curated for hit in found] == [True, True, False, False]


def test_a_section_named_in_the_question_stays_first() -> None:
    found = prefer(hits("a", "b", "c", direct="a"), ["a", "c"], 3)
    assert names(found) == ["a", "c", "b"]


def test_sections_the_search_missed_fill_the_places_left() -> None:
    assert names(prefer(hits("a", "b"), ["x", "b", "y", "z"], 3)) == ["b", "x", "y", "a"]


def test_no_more_than_the_limit() -> None:
    assert names(prefer(hits("a", "b", "c", "d"), ["b", "c", "d"], 2)) == ["b", "c", "a", "d"]


def test_nothing_changes_without_curated_sections() -> None:
    assert prefer(hits("a", "b"), [], 3) == hits("a", "b")
