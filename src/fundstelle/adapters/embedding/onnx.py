"""Embeddings with ONNX Runtime on the CPU.

The models are quantised to 8 bits and pinned by revision and checksum. Every text is
embedded alone: with dynamic quantisation the result would depend on the rest of a batch.
"""

import hashlib
from dataclasses import dataclass
from enum import Enum, auto
from functools import cached_property
from typing import Any

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from tokenizers import CompiledTokenizer, Tokenizer, Truncation

from fundstelle.domain.errors import FundstelleError

_MAX_TOKENS = 512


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
    vocabulary_sha256: str
    pooling: Pooling
    query_prefix: str = ""
    passage_prefix: str = ""


MODELS = {
    "intfloat/multilingual-e5-small": OnnxModel(
        repository="Xenova/multilingual-e5-small",
        revision="761b726dd34fb83930e26aab4e9ac3899aa1fa78",
        model_sha256="f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
        vocabulary_sha256="0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        pooling=Pooling.MEAN,
        query_prefix="query: ",
        passage_prefix="passage: ",
    ),
    "intfloat/multilingual-e5-base": OnnxModel(
        repository="Xenova/multilingual-e5-base",
        revision="1ec9243030a27d1a115d5c340572074c125b58b2",
        model_sha256="df7a9a29309e3ad491e1783adf8baee710262cc06079c7cbab63c630277fac94",
        vocabulary_sha256="62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
        pooling=Pooling.MEAN,
        query_prefix="query: ",
        passage_prefix="passage: ",
    ),
    "BAAI/bge-m3": OnnxModel(
        repository="Xenova/bge-m3",
        revision="4de13258303883538bd53b696b452bf8099f0858",
        model_sha256="0826f8c1ab9edf1801db86c61919d4d108e8bfc0b809ec823ad366882ff0b77d",
        vocabulary_sha256="6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790",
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

    @cached_property
    def _tokenizer(self) -> CompiledTokenizer:
        tokenizer = Tokenizer.from_file(self._file("tokenizer.json", self._model.vocabulary_sha256))
        tokenizer.padding = None
        tokenizer.truncation = Truncation(max_length=_MAX_TOKENS)
        return tokenizer.compile()

    @cached_property
    def _session(self) -> Any:
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False  # less memory for slightly more time
        return onnxruntime.InferenceSession(
            self._file("onnx/model_quantized.onnx", self._model.model_sha256),
            options,
            providers=["CPUExecutionProvider"],
        )

    def embed_query(self, text: str) -> list[float]:
        return self._embed(self._model.query_prefix + text)

    def embed_passage(self, text: str) -> list[float]:
        return self._embed(self._model.passage_prefix + text)

    def _embed(self, text: str) -> list[float]:
        encoded = self._tokenizer.encode(text)
        values = {
            "input_ids": encoded.ids,
            "attention_mask": encoded.attention_mask,
            "token_type_ids": encoded.type_ids,
        }
        inputs = {item.name for item in self._session.get_inputs()}
        feed = {
            name: np.array([value], dtype=np.int64)
            for name, value in values.items()
            if name in inputs
        }
        tokens = np.asarray(self._session.run(None, feed)[0][0], dtype=np.float64)
        vector = tokens.mean(axis=0) if self._model.pooling is Pooling.MEAN else tokens[0]
        return [float(value) for value in vector / np.linalg.norm(vector)]

    def _file(self, name: str, sha256: str) -> str:
        path = hf_hub_download(self._model.repository, name, revision=self._model.revision)
        with open(path, "rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != sha256:
            raise EmbeddingModelError(f"Prüfsumme von {self._model.repository}/{name} ist falsch")
        return path
