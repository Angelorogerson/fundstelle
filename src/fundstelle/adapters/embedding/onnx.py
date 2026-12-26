"""Embeddings with ONNX Runtime on the CPU.

The models are quantised to 8 bits and pinned by revision and checksum. Every text is
embedded alone: with dynamic quantisation the result would depend on the rest of a batch.
"""

import hashlib
from dataclasses import dataclass
from enum import Enum, auto
from functools import cached_property
from threading import Lock
from typing import Any

import numpy as np
import onnxruntime
import sentencepiece
from huggingface_hub import hf_hub_download

from fundstelle.domain.errors import FundstelleError

_MAX_TOKENS = 512

# All models share the vocabulary of XLM-RoBERTa. The original file needs far less memory
# than tokenizer.json (about 350 MB), but its numbers are shifted by one.
_VOCABULARY = (
    "intfloat/multilingual-e5-small",
    "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "sentencepiece.bpe.model",
    "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
)
_START, _END, _UNKNOWN = 0, 2, 3


class EmbeddingModelError(FundstelleError):
    """The model is unknown or its file is not the expected one."""


class Pooling(Enum):
    MEAN = auto()
    FIRST_TOKEN = auto()


@dataclass(frozen=True)
class OnnxModel:
    repository: str
    revision: str
    model_sha256: str
    pooling: Pooling
    query_prefix: str = ""
    passage_prefix: str = ""
    file: str = "onnx/model_quantized.onnx"


MODELS = {
    "intfloat/multilingual-e5-small": OnnxModel(
        # The file of the authors, under the licence of the model (MIT)
        repository="intfloat/multilingual-e5-small",
        revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
        model_sha256="dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
        pooling=Pooling.MEAN,
        query_prefix="query: ",
        passage_prefix="passage: ",
        file="onnx/model_qint8_avx512_vnni.onnx",
    ),
    "intfloat/multilingual-e5-base": OnnxModel(
        repository="Xenova/multilingual-e5-base",
        revision="1ec9243030a27d1a115d5c340572074c125b58b2",
        model_sha256="df7a9a29309e3ad491e1783adf8baee710262cc06079c7cbab63c630277fac94",
        pooling=Pooling.MEAN,
        query_prefix="query: ",
        passage_prefix="passage: ",
    ),
    "BAAI/bge-m3": OnnxModel(
        repository="Xenova/bge-m3",
        revision="4de13258303883538bd53b696b452bf8099f0858",
        model_sha256="0826f8c1ab9edf1801db86c61919d4d108e8bfc0b809ec823ad366882ff0b77d",
        pooling=Pooling.FIRST_TOKEN,
    ),
}


class OnnxEmbedder:
    """Downloads and loads the model on first use, not when only its name is needed."""

    def __init__(self, model_name: str) -> None:
        if model_name not in MODELS:
            raise EmbeddingModelError(
                f"Unbekanntes Modell {model_name}, möglich sind {', '.join(MODELS)}"
            )
        self.model_name = model_name
        self._model = MODELS[model_name]
        self._loading = Lock()

    @cached_property
    def _vocabulary(self) -> Any:
        return sentencepiece.SentencePieceProcessor(model_file=_download(*_VOCABULARY))

    @cached_property
    def _session(self) -> Any:
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False  # less memory for slightly more time
        # One question is short. Several threads wait for each other in a loop, and that uses
        # up the 0.1 CPU of the hosting: up to 5.8 s instead of 0.2 s per question (ADR-0005).
        options.intra_op_num_threads = 1
        return onnxruntime.InferenceSession(
            _download(
                self._model.repository,
                self._model.revision,
                self._model.file,
                self._model.model_sha256,
            ),
            options,
            providers=["CPUExecutionProvider"],
        )

    def embed_query(self, text: str) -> list[float]:
        return self._embed(self._model.query_prefix + text)

    def embed_passage(self, text: str) -> list[float]:
        return self._embed(self._model.passage_prefix + text)

    def _embed(self, text: str) -> list[float]:
        # Two first questions at the same time would load the model twice, and the hosting has
        # memory for one only.
        with self._loading:
            vocabulary, session = self._vocabulary, self._session
        pieces = vocabulary.encode(text.strip())[: _MAX_TOKENS - 2]
        ids = [_START, *(piece + 1 if piece else _UNKNOWN for piece in pieces), _END]
        values = {
            "input_ids": ids,
            "attention_mask": [1] * len(ids),
            "token_type_ids": [0] * len(ids),
        }
        inputs = {item.name for item in session.get_inputs()}
        feed = {
            name: np.array([value], dtype=np.int64)
            for name, value in values.items()
            if name in inputs
        }
        tokens = np.asarray(session.run(None, feed)[0][0], dtype=np.float64)
        vector = tokens.mean(axis=0) if self._model.pooling is Pooling.MEAN else tokens[0]
        return [float(value) for value in vector / np.linalg.norm(vector)]


def _download(repository: str, revision: str, name: str, sha256: str) -> str:
    path = hf_hub_download(repository, name, revision=revision)
    with open(path, "rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != sha256:
        raise EmbeddingModelError(f"Prüfsumme von {repository}/{name} ist falsch")
    return path
