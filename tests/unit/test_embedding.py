"""Embedders without a model file."""

import pytest

from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.embedding.memory import MemoryVectorSearch
from fundstelle.adapters.embedding.onnx import EmbeddingModelError, OnnxEmbedder


def test_unknown_model_is_rejected() -> None:
    with pytest.raises(EmbeddingModelError, match="Unbekanntes Modell"):
        OnnxEmbedder("some/model")


def test_model_is_not_loaded_for_its_name() -> None:
    assert OnnxEmbedder("BAAI/bge-m3").model_name == "BAAI/bge-m3"


def test_memory_search_ranks_by_similarity() -> None:
    fake = FakeEmbedder()
    texts = {"a": "Klausur und Note", "b": "Note", "c": "Praktikum"}
    search = MemoryVectorSearch({key: fake.embed_passage(text) for key, text in texts.items()})
    hits = search.search(fake.embed_query("note"), 2)
    assert [(hit.section_id, hit.rank) for hit in hits] == [("b", 1), ("a", 2)]
    assert hits[0].score == pytest.approx(1)
