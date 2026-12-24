**Changelog**

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [Semantic Versioning](https://semver.org/).

**Unreleased**

- Project structure with layer rules checked by import-linter
- Settings with startup check
- First migration (pgvector extension)
- Ingest of a regulation: read the PDF, clean it, detect sections, split them, check and store them
- Commands `ingest`, `sections`, `documents` and `documents activate`
- The corpus file is now the unprotected publication of the university; the wording is the same
- CI: lint, unit tests, integration tests, secret scan
