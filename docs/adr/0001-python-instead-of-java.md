**ADR-0001: Python statt Java**

Stand: 25.12.2026. Status: angenommen.

**Frage**

In welcher Sprache wird Fundstelle geschrieben?

**Entscheidung**

Python 3.13 mit FastAPI, Pydantic und SQLAlchemy 2. Erwogen wurden Java mit Spring AI oder LangChain4j und TypeScript.

**Gründe**

- Die Werkzeuge für Embeddings, ONNX und Auswertung sind in Python am weitesten entwickelt, ebenso Beispiele und Dokumentation.
- Einlesen, Suche, Antwort und Messung bleiben in einer Sprache. Die Auswertung nutzt denselben Code wie der Dienst.

**Folgen**

- Python prüft Typen nicht von selbst. Dafür laufen mypy im strengen Modus, ruff und die Schichtregeln in der CI.
- Festgelegt ist genau eine Python-Version (`>=3.13,<3.14`). Ein Wechsel ist eine eigene Änderung.

**Kippt, wenn**

Kein Grund absehbar.
