"""T-U-24 to T-U-28: rank fusion and context (FR-SU-04, FR-SU-05)."""

from hypothesis import given
from hypothesis import strategies as st

from fundstelle.domain.context import select_context
from fundstelle.domain.fusion import FusionWeights, fuse
from fundstelle.domain.models import RankedHit, Section

DEFAULT = FusionWeights()


def ranking(*ids: str) -> list[RankedHit]:
    return [
        RankedHit(section_id, int(section_id.rpartition(".")[2]), rank, 0.5)
        for rank, section_id in enumerate(ids, 1)
    ]


def test_worked_example() -> None:  # T-U-24, T-U-25
    lexical = ranking("rpo-2021:§9.1", "spo-2023:§15.2", "spo-2023:§15.3")
    vector = [
        RankedHit("spo-2023:§15.2", 2, 1, 0.9),
        RankedHit("spo-2023:§16.1", 9, 2, 0.8),
        RankedHit("rpo-2021:§9.1", 1, 4, 0.7),
    ]
    assert [(hit.section_id, round(hit.score, 6)) for hit in fuse(lexical, vector, DEFAULT)] == [
        ("spo-2023:§15.2", 0.032522),
        ("rpo-2021:§9.1", 0.032018),
        ("spo-2023:§16.1", 0.016129),
        ("spo-2023:§15.3", 0.015873),
    ]


def test_ties() -> None:  # T-U-26
    by_document = fuse(ranking("b-2020:§1.1"), ranking("a-2020:§1.2"), DEFAULT)
    assert [hit.section_id for hit in by_document] == ["a-2020:§1.2", "b-2020:§1.1"]
    by_position = fuse(ranking("a-2020:§1.10"), ranking("a-2020:§1.9"), DEFAULT)
    assert [hit.section_id for hit in by_position] == ["a-2020:§1.9", "a-2020:§1.10"]


def test_better_single_rank_wins_a_tie() -> None:  # T-U-26
    # With k = 0: 1/2 + 1/2 equals 1/1.
    lexical = [RankedHit("a:§1", 1, 2, 0), RankedHit("b:§2", 2, 1, 0)]
    hits = fuse(lexical, [RankedHit("a:§1", 1, 2, 0)], FusionWeights(k=0))
    assert [(hit.section_id, hit.score) for hit in hits] == [("b:§2", 1), ("a:§1", 1)]


def test_weights() -> None:
    weights = FusionWeights(lexical=0.5)
    hits = fuse(ranking("a:§1.1"), ranking("b:§1.2"), weights)
    assert [hit.section_id for hit in hits] == ["b:§1.2", "a:§1.1"]


ids = st.lists(st.integers(1, 30).map(lambda n: f"d:§1.{n}"), unique=True, max_size=20)


@given(ids, ids)
def test_order_of_lists_does_not_matter(first: list[str], second: list[str]) -> None:  # T-U-27
    def result(a: list[str], b: list[str]) -> list[tuple[str, float]]:
        return [(hit.section_id, hit.score) for hit in fuse(ranking(*a), ranking(*b), DEFAULT)]

    assert result(first, second) == result(second, first)


def section(length: int) -> Section:
    return Section("d:§1", "§1", "§ 1", "", 1, 1, 1, "x" * length, "", ())


def test_context() -> None:  # T-U-28
    sections = [section(n) for n in (400, 700, 500, 100, 1, 2)]
    chosen = select_context(sections, max_sections=4, max_chars=1001)
    assert [(item.number, item.section.char_count) for item in chosen] == [
        (1, 400),
        (2, 500),
        (3, 100),
        (4, 1),
    ]
    assert len(select_context(sections, 2, 6000)) == 2
