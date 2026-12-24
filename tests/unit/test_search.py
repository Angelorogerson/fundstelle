"""T-U-23: references in questions, and the order of hits (FR-SU-02)."""

import pytest

from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.domain.fusion import FusionWeights
from fundstelle.domain.models import RankedHit, Retriever, SearchHit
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
    def search(self, query: str, k: int) -> list[RankedHit]:
        return [RankedHit("a", 1, 1, 0.9), RankedHit("b", 2, 2, 0.5), RankedHit("c", 3, 3, 0.1)][:k]

    def sections_for_reference(self, path: str) -> list[RankedHit]:
        return [RankedHit("b", 2, 1, 0), RankedHit("x", 9, 2, 0)] if path == "§15" else []


class FakeVectorSearch:
    def search(self, vector: list[float], k: int) -> list[RankedHit]:
        return [RankedHit("c", 3, 1, 0.8), RankedHit("x", 9, 2, 0.7)][:k]


def search(question: str, retriever: Retriever, k: int = 20) -> list[SearchHit]:
    service = SearchService(
        FakeLexicalSearch(),
        FakeVectorSearch(),
        FakeEmbedder(),
        k_lexical=k,
        k_vector=k,
        weights=FusionWeights(),
    )
    return service.search(question, retriever)


def order(hits: list[SearchHit]) -> list[str]:
    assert [hit.rank for hit in hits] == list(range(1, len(hits) + 1))
    return [hit.section_id for hit in hits]


def test_single_searches_keep_their_order() -> None:  # T-U-29
    assert order(search("Wie oft?", Retriever.LEXICAL)) == ["a", "b", "c"]
    hits = search("Wie oft?", Retriever.VECTOR)
    assert order(hits) == ["c", "x"]
    assert (hits[0].cosine, hits[0].lexical_rank) == (0.8, None)


def test_hybrid_prefers_sections_in_both_lists() -> None:
    assert order(search("Wie oft?", Retriever.HYBRID)) == ["c", "a", "b", "x"]


def test_named_sections_come_first() -> None:  # T-U-23
    hits = search("Was steht in § 15?", Retriever.LEXICAL, k=3)
    assert order(hits) == ["b", "x", "a"]
    assert [hit.direct for hit in hits] == [True, True, False]
    # The meaning of the question orders the named sections among themselves.
    assert order(search("Was steht in § 15?", Retriever.HYBRID)) == ["x", "b", "c", "a"]
