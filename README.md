**Fundstelle**

Fundstelle beantwortet Fragen zu Prüfungsordnungen – mit Beleg oder gar nicht.

[![ci](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml/badge.svg)](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml)

*English summary:* Fundstelle will answer questions about German university examination regulations and cite the exact section for every statement. If the regulations do not support an answer, it abstains. Status: early development, no usable release yet.

**Stand**

- Vorhanden: Projektgerüst, Konfiguration mit Startprüfung, erste Migration, CI.
- Noch nicht vorhanden: Einlesen, Suche, Antworten, Oberfläche. Es gibt noch keinen öffentlichen Dienst und keine Messwerte.

**Geplante Arbeitsweise**

- Die Ordnung wird nach Paragraf und Absatz gegliedert.
- Volltextsuche und Vektorsuche werden kombiniert.
- Jede Aussage braucht einen gültigen Beleg; ohne Beleg wird sie nicht angezeigt.
- Reichen die gefundenen Stellen nicht, enthält sich das System.

**Entwicklung**

Voraussetzungen: [uv](https://docs.astral.sh/uv/) und Docker.

```
uv sync
docker compose up -d db
uv run fundstelle db upgrade
```

Prüfungen: `uv run ruff check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest`. Die Integrationstests laufen nur mit einer eigenen leeren Datenbank in `FUNDSTELLE_TEST_DATABASE_URL`; sie wird dabei verändert. Alle Einstellungen stehen in `.env.example`.

**Hinweise**

- Privates Projekt, kein Angebot der htw saar, keine verbindliche Auskunft und keine Rechtsberatung.
- Code unter MIT. Quellen und Geltung der Ordnungen: [data/corpus/SOURCES.md](data/corpus/SOURCES.md).
