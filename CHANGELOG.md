**Changelog**

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [Semantic Versioning](https://semver.org/).

**Unreleased**

- Project structure with layer rules checked by import-linter
- Settings with startup check
- First migration (pgvector extension)
- Ingest of a regulation: read the PDF, clean it, detect sections, split them, check and store them
- Commands `ingest`, `sections`, `documents` and `documents activate`
- The corpus file is now the unprotected publication of the university; the wording is the same
- German full-text search with direct hits for sections named in the question; command `search`
- Gold standard with 110 draft questions; command `gold check`
- Retrieval metrics, stored runs, comparison and report; commands `eval run`, `eval compare`, `eval report`
- Embeddings with multilingual-e5-small on ONNX Runtime; command `index`
- Vector search and hybrid search with reciprocal rank fusion; option `--retriever`
- Quality gate for the search; command `eval gate` and job `retrieval-gate`
- CI: lint, unit tests, integration tests, secret scan
