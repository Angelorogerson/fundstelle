"""Deterministic embedder for tests: texts with common words are similar."""

import math
import re
import zlib

_DIMENSION = 64


class FakeEmbedder:
    model_name = "fake"

    def embed_query(self, text: str) -> list[float]:
        return self.embed_passage(text)

    def embed_passage(self, text: str) -> list[float]:
        vector = [0.0] * _DIMENSION
        for word in re.findall(r"\w+", text.lower()) or [""]:
            vector[zlib.crc32(word.encode()) % _DIMENSION] += 1
        length = math.hypot(*vector)
        return [value / length for value in vector]
