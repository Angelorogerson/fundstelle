"""T-U-23: references in questions, and the order of hits (FR-SU-02)."""

import pytest

from fundstelle.domain.models import SearchHit
from fundstelle.domain.references import question_references
from fundstelle.services.search import SearchService


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Was steht in §15?", ("§15",)),
        ("Was regelt § 15 Abs. 2?", ("§15.2",)),
        ("paragraph 15a Absatz 2 bitte", ("§15a.2",)),
        ("Paragraf 3 und § 4", ("§3", "§4")),
        ("Was heißt § 23 Absatz 1 RPO?", ("§23.1",)),
        ("Was regelt § 77 SHSG?", ()),
        ("Reichen 15 Prozent?", ()),
    ],
)
def test_question_references(question: str, expected: tuple[str, ...]) -> None:
    assert question_references(question) == expected


class FakeLexicalSearch:
    def search(self, query: str, k: int) -> list[SearchHit]:
        return [SearchHit("a", 1, 0.9), SearchHit("b", 2, 0.5), SearchHit("c", 3, 0.1)][:k]

    def sections_for_reference(self, path: str) -> list[str]:
        return ["b", "x"] if path == "§15" else []


def test_named_sections_come_first() -> None:
    hits = SearchService(FakeLexicalSearch(), k=3).search("Was steht in § 15?")
    assert hits == [
        SearchHit("b", 1, 0.5, direct=True),
        SearchHit("x", 2, 0.0, direct=True),
        SearchHit("a", 3, 0.9),
    ]


def test_order_stays_without_reference() -> None:
    hits = SearchService(FakeLexicalSearch(), k=20).search("Wie oft?")
    assert [(hit.section_id, hit.rank) for hit in hits] == [("a", 1), ("b", 2), ("c", 3)]
