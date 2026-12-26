"""Embedders without a model file."""

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from fundstelle.adapters.embedding import onnx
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


def test_simultaneous_first_questions_load_the_model_once(monkeypatch: pytest.MonkeyPatch) -> None:
    loaded: list[str] = []

    class Vocabulary:
        def __init__(self, model_file: str) -> None:
            loaded.append("vocabulary")
            time.sleep(0.05)

        def encode(self, text: str) -> list[int]:
            return [1, 2]

    class Session:
        def __init__(self, *arguments: object, **options: object) -> None:
            loaded.append("session")
            time.sleep(0.05)

        def get_inputs(self) -> list[object]:
            return []

        def run(self, names: None, feed: dict[str, object]) -> list[list[list[list[float]]]]:
            return [[[[3.0, 4.0]]]]

    monkeypatch.setattr(onnx, "_download", lambda *file: "file")
    monkeypatch.setattr(onnx.sentencepiece, "SentencePieceProcessor", Vocabulary)
    monkeypatch.setattr(onnx.onnxruntime, "InferenceSession", Session)
    embedder = onnx.OnnxEmbedder("intfloat/multilingual-e5-small")
    start = Barrier(8)

    def ask(number: int) -> list[float]:
        start.wait(timeout=10)
        return embedder.embed_query("Frage")

    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(ask, range(8)))
    assert answers == [[0.6, 0.8]] * 8
    assert loaded == ["vocabulary", "session"]
