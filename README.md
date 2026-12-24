**Fundstelle**

Fundstelle beantwortet Fragen zu Prüfungsordnungen – mit Beleg oder gar nicht.

[![ci](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml/badge.svg)](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml)

*English summary:* Fundstelle will answer questions about German university examination regulations and cite the exact section for every statement. If the regulations do not support an answer, it abstains. Status: early development, no usable release yet.

**Stand**

- Vorhanden: Einlesen einer Ordnung als PDF in Abschnitte mit stabilen Kennungen, mit Prüfbericht.
- Vorhanden: Volltextsuche, 110 Goldfragen (Entwurf, noch nicht von einem Menschen bestätigt) und Messung der Suche.
- Vorhanden: hybride Suche aus Volltext und Vektoren. Recall@5 beträgt 0,84 auf dem Entwicklungsteil (vorläufig).
- Noch nicht vorhanden: Antworten, Oberfläche. Es gibt noch keinen öffentlichen Dienst.

**Geplante Arbeitsweise**

- Die Ordnung wird nach Paragraf und Absatz gegliedert.
- Jede Aussage braucht einen gültigen Beleg; ohne Beleg wird sie nicht angezeigt.
- Reichen die gefundenen Stellen nicht, enthält sich das System.

**Entwicklung**

Voraussetzungen: [uv](https://docs.astral.sh/uv/) und Docker.

```
uv sync
docker compose up -d db
uv run fundstelle db upgrade
```

Die mitgelieferte Ordnung einlesen und ansehen:

```
uv run fundstelle ingest data/corpus/rpo-2026.pdf --doc-key rpo-2026 --title "Rahmenprüfungsordnung der htw saar" --short-title RPO --version-label "Fassung vom 14.07.2026" --valid-from 2026-10-01 --applies-to "alle Bachelor- und Master-Studiengänge der htw saar"
uv run fundstelle sections rpo-2026 --path §23 --full
```

Suchen und messen (`index` lädt beim ersten Mal ein Modell von etwa 125 MB):

```
uv run fundstelle index
uv run fundstelle search "Wie oft darf ich eine Prüfung wiederholen?"
uv run fundstelle gold check
uv run fundstelle eval run
```

Aufbau und Regeln: [docs/architecture.md](docs/architecture.md). Messung und erste Ergebnisse: [docs/evaluation.md](docs/evaluation.md).

Prüfungen: `uv run ruff check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest`. Die Integrationstests laufen nur mit einer eigenen leeren Datenbank in `FUNDSTELLE_TEST_DATABASE_URL`; sie wird dabei verändert. Alle Einstellungen stehen in `.env.example`.

**Hinweise**

- Privates Projekt, kein Angebot der htw saar, keine verbindliche Auskunft und keine Rechtsberatung.
- Code unter MIT. Quellen und Geltung der Ordnungen: [data/corpus/SOURCES.md](data/corpus/SOURCES.md).
