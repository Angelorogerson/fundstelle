"""T-I-13: the real embedding model. Downloads 135 MB, so it only runs in CI."""

import math
import os

import pytest

from fundstelle.adapters.embedding.onnx import MODELS, EmbeddingModelError, OnnxEmbedder

pytestmark = pytest.mark.skipif(not os.environ.get("CI"), reason="downloads a model")

NAME = "intfloat/multilingual-e5-small"


@pytest.fixture(scope="module")
def embedder() -> OnnxEmbedder:
    return OnnxEmbedder(NAME)


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_vectors_are_normalised(embedder: OnnxEmbedder) -> None:
    vector = embedder.embed_query("Wie oft darf ich wiederholen?")
    assert len(vector) == 384
    assert math.hypot(*vector) == pytest.approx(1)


def test_prefixes_are_used(embedder: OnnxEmbedder) -> None:
    assert embedder.embed_query("Prüfung") != embedder.embed_passage("Prüfung")
    assert embedder.embed_query("passage: x") != embedder.embed_passage("x")


def test_meaning_counts_without_common_words(embedder: OnnxEmbedder) -> None:
    question = embedder.embed_query("Ich bin durchgefallen, darf ich nochmal schreiben?")
    fitting = embedder.embed_passage("Nicht bestandene Prüfungen können wiederholt werden.")
    other = embedder.embed_passage("Der Fakultätsrat wählt zwei Professorinnen in den Ausschuss.")
    assert cosine(question, fitting) > cosine(question, other)


def test_wrong_file_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    monkeypatch.setitem(MODELS, NAME, replace(MODELS[NAME], vocabulary_sha256="0" * 64))
    with pytest.raises(EmbeddingModelError, match="Prüfsumme"):
        OnnxEmbedder(NAME).embed_query("x")
