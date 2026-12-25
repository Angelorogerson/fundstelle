**Fundstelle**

Fundstelle beantwortet Fragen zu Prüfungsordnungen – mit Beleg oder gar nicht.

[![ci](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml/badge.svg)](https://github.com/Angelorogerson/fundstelle/actions/workflows/ci.yml)

*English summary:* Fundstelle answers questions about German university examination regulations and cites the exact section for every statement. If the regulations do not support an answer, it abstains. The application runs locally and in a container; there is no public service yet, and the quality of the answers has not been measured with a real language model.

**Stand**

- Vorhanden: Einlesen der Ordnung, hybride Suche, Antworten mit Beleg, Oberfläche, API, Container-Image, Meldungen zu Antworten, Limits, Fehlerberichte ohne Fragetext und Wochenübersicht.
- Gemessen: Die Suche findet auf dem Entwicklungsteil im Mittel 84 Prozent der richtigen Abschnitte unter den ersten fünf (Recall@5 0,84). Das ist vorläufig, denn die 110 Goldfragen hat noch kein Mensch bestätigt.
- Noch nicht gemessen: wie gut die Antworten sind. Bisher liefen sie nur mit einer Attrappe statt eines Sprachmodells.
- Es gibt noch keinen öffentlichen Dienst.

**So entsteht eine Antwort**

1. Die Ordnung ist nach Paragraf und Absatz gegliedert. Jeder Abschnitt hat eine feste Kennung.
2. Volltextsuche und Vektorsuche suchen passende Abschnitte, ihre Ranglisten werden zusammengeführt.
3. Ist die Suche zu schwach, enthält sich Fundstelle, ohne das Sprachmodell zu fragen.
4. Sonst bekommt das Sprachmodell bis zu sechs Abschnitte und muss zu jeder Aussage deren Nummern nennen.
5. Der Code prüft jede Aussage. Ohne gültigen Beleg wird sie entfernt. Bleibt keine übrig, enthält sich Fundstelle.
6. Fällt das Sprachmodell aus, zeigt die Seite die gefundenen Abschnitte.

Geprüft wird, dass ein Beleg existiert und dem Modell vorlag. Ob der Abschnitt die Aussage inhaltlich deckt, kann nur die Messung zeigen.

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

Die ganze Anwendung starten, hier mit der Attrappe statt eines Sprachmodells. Sie gibt nur Sätze aus den gefundenen Abschnitten wieder:

```
FUNDSTELLE_LLM_MODE=fake uv run fundstelle serve
```

Danach [http://127.0.0.1:8000](http://127.0.0.1:8000) öffnen. Für echte Antworten [Ollama](https://ollama.com) installieren, ein Modell laden und `FUNDSTELLE_LLM_MODE=ollama` mit `FUNDSTELLE_OLLAMA_MODEL` setzen.

Aufbau und Regeln: [docs/architecture.md](docs/architecture.md). Messung und erste Ergebnisse: [docs/evaluation.md](docs/evaluation.md). Entscheidungen: [docs/adr](docs/adr). Betrieb: [docs/operations.md](docs/operations.md). Lizenzen: [docs/licenses.md](docs/licenses.md).

Prüfungen: `uv run ruff check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest`. Die Integrationstests laufen nur mit einer eigenen leeren Datenbank in `FUNDSTELLE_TEST_DATABASE_URL`; sie wird dabei verändert. Alle Einstellungen stehen in `.env.example`.

**Hinweise**

- Privates Projekt, kein Angebot der htw saar, keine verbindliche Auskunft und keine Rechtsberatung.
- Code unter MIT. Quellen und Geltung der Ordnungen: [data/corpus/SOURCES.md](data/corpus/SOURCES.md).
