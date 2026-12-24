"""T-I-13: the real embedding model. Downloads 123 MB, so it only runs in CI."""

import math
import os
from typing import Any

import pytest

from fundstelle.adapters.embedding.onnx import MODELS, EmbeddingModelError, OnnxEmbedder

pytestmark = pytest.mark.skipif(not os.environ.get("CI"), reason="downloads a model")

NAME = "intfloat/multilingual-e5-small"
EXPECTED = [0, 41, 1294, 12, 4887, 21315, 43713, 654, 4077, 71427, 32, 6, 3, 2]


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


def test_token_numbers(embedder: OnnxEmbedder, monkeypatch: pytest.MonkeyPatch) -> None:
    """Expected numbers come from the tokenizer.json of the same model."""
    seen = []
    run = embedder._session.run

    class Session:
        get_inputs = embedder._session.get_inputs

        def run(self, names: None, feed: dict[str, Any]) -> Any:
            seen.append(feed["input_ids"][0].tolist())
            return run(names, feed)

    monkeypatch.setitem(embedder.__dict__, "_session", Session())
    embedder.embed_query("Wie oft darf ich wiederholen? \U0001f980")
    assert seen == [EXPECTED]


def test_long_text_is_cut(embedder: OnnxEmbedder) -> None:
    assert len(embedder.embed_passage("Wort " * 2000)) == 384


def test_wrong_file_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    monkeypatch.setitem(MODELS, NAME, replace(MODELS[NAME], model_sha256="0" * 64))
    with pytest.raises(EmbeddingModelError, match="Prüfsumme"):
        OnnxEmbedder(NAME).embed_query("x")
