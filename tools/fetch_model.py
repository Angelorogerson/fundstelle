"""Fetch the embedding model into the cache of Hugging Face, for the build of the image.

The adapter checks revision and checksum. One embedding shows that the files can be used.
"""

from fundstelle.bootstrap import build_embedder
from fundstelle.config import load_settings

embedder = build_embedder(load_settings())
dimension = len(embedder.embed_query("Probe"))
print(f"{embedder.model_name}: {dimension} Dimensionen")
