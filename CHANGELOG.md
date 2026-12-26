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
- Answers with evidence: prompt, check of citations, abstention, hints on deadlines, contacts and terms; command `ask`
- Thresholds for the abstention before the language model, measured on the development split
- Language models: Ollama, OpenAI-compatible services with a daily limit, replay of recorded answers; command `record`
- Curated content: 12 life situations, 25 terms, 11 contacts; command `content check`
- HTTP API with problem details, rate limit, security headers and JSON logs; query log without the text of a question; commands `serve` and `log prune`
- Pages for questions, sections and search; they work without JavaScript
- Metrics for answers, judge model checked against ratings by hand, HTML report; commands `eval calibrate`, `eval sample`, `eval judge`
- Container image, release and monitoring workflows, scripts to rebuild the database and to test a running service
- Operations guide, drafts of the legal texts, decision records, overview of licences
- Embedding model now from its authors (MIT), one thread per question
- Reports on answers without free text; commands `reports list` and `reports close`
- Rate limit in the database, role `fundstelle_app` with minimal rights; command `db app-role`
- Old entries of the query log and closed reports are deleted at start and once a day
- Legal pages, notices that match the operating mode, banner for a newer version; production refuses drafts
- Error reports to Sentry without the text of an exception; commands `test-alarm` and `stats weekly`
- Sections of a chosen life situation lead the context, also for an example that was typed
- Security tests, contract tests and browser tests; `docs/security.md`
- Simultaneous first questions after a start load the embedding model once; before, the container ran out of memory
- Load and outage tests with the limits of the free hosting
- The number of a source stays beside its link on small screens
- CI: lint, unit tests, integration tests, secret scan
