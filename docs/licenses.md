**Lizenzen**

Stand: 25.12.2026. Übersicht für den öffentlichen Dienst und das veröffentlichte Docker-Image (OP-4). Keine Rechtsberatung. "Offen" heißt: auf den geprüften Seiten nicht belegt.

**Kurzfassung**

- Eigener Code: MIT ([LICENSE](../LICENSE)). Der Text der Ordnung fällt nicht darunter ([SOURCES.md](../data/corpus/SOURCES.md)).
- Bibliotheken: keine Lizenz steht einem öffentlichen Dienst entgegen.
- Embedding-Modell: MIT. Für die umgewandelte ONNX-Datei nennt ihr Anbieter keine Lizenz (offen).
- Sprachmodell: noch nicht gewählt. Drei Kandidaten stehen unter Apache 2.0, einer unter MIT.

**Embedding-Modell**

| Bestandteil | Quelle | Lizenz | Geprüft |
|---|---|---|---|
| Modell `multilingual-e5-small` | [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | MIT | Modellkarte (`license: mit`) |
| Vokabular `sentencepiece.bpe.model` | dieselbe Quelle | MIT | wie oben |
| ONNX-Fassung, auf 8 Bit quantisiert | [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small) | offen | Modellkarte nennt das Ausgangsmodell, aber keine Lizenz; keine Lizenzdatei |

- Beide Dateien liegen im Docker-Image. Sie werden also weitergegeben, nicht nur genutzt. MIT verlangt dafür den Hinweis auf Urheber und Lizenz; diese Übersicht liegt deshalb im Image.
- Das Ausgangsmodell enthält keine Datei mit Lizenztext und nennt die Lizenz nur in der Modellkarte.
- Ausweg für die ONNX-Fassung: die Datei selbst aus dem Ausgangsmodell erzeugen oder den Anbieter nach der Lizenz fragen. Bei einer eigenen Datei ändern sich Prüfsumme und Vektoren; danach sind Index, Bezugswert und Schwellen neu zu bestimmen.

**Kandidaten für das Sprachmodell (ADR-0016)**

| Modell bei Cloudflare | Modellkarte | Lizenz |
|---|---|---|
| `@cf/google/gemma-4-26b-a4b-it` | [google/gemma-4-26B-A4B-it](https://huggingface.co/google/gemma-4-26B-A4B-it) | Apache 2.0 |
| `@cf/zai-org/glm-4.7-flash` | [zai-org/GLM-4.7-Flash](https://huggingface.co/zai-org/GLM-4.7-Flash) | MIT |
| `@cf/openai/gpt-oss-20b` | [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) | Apache 2.0, dazu eine kurze Nutzungsrichtlinie |
| `@cf/ibm-granite/granite-4.0-h-micro` | [ibm-granite/granite-4.0-h-micro](https://huggingface.co/ibm-granite/granite-4.0-h-micro) | Apache 2.0 |

- Geprüft am 25.12.2026: Lizenzangabe der Modellkarten; alle vier Modelle stehen im [Katalog](https://developers.cloudflare.com/workers-ai/models/) von Cloudflare.
- Der Dienst ruft das Modell nur auf und gibt es nicht weiter. Apache 2.0 und MIT enthalten keine Auflagen für die Antworten.
- Die Nutzungsrichtlinie von gpt-oss-20b verlangt, geltendes Recht einzuhalten, und nennt keine weiteren Auflagen.
- Frühere Kandidaten, im Katalog nicht mehr vorhanden:
  - `qwen3-30b-a3b-fp8`: laut [Ankündigung](https://developers.cloudflare.com/changelog/post/2026-11-05-planned-model-deprecations/) seit 20.11.2026 abgeschaltet.
  - `llama-3.1-8b-instruct-fp8-fast`: Die Modellseite leitet auf den Katalog um. Eine Ankündigung zur Abschaltung wurde nicht gefunden.
- Offen: ob Nutzungsbedingungen von Cloudflare die Antworten zusätzlich beschränken. Gehört zur Prüfung der Verträge (OP-7, AP-7.12).
- Offen: Lizenz des lokalen Modells aus der Ollama-Bibliothek, mit dem Aufzeichnungen entstehen. Sie wird mit der Wahl geprüft (ADR-0006), bevor Aufzeichnungen veröffentlicht werden.

**Bibliotheken der Anwendung**

Quelle: Metadaten der Pakete, Versionen nach `uv.lock`.

| Bibliothek | Lizenz |
|---|---|
| FastAPI, Pydantic, pydantic-settings, SQLAlchemy, Alembic, Typer, PyYAML | MIT |
| ONNX Runtime | MIT, dazu Hinweise zu enthaltenen Teilen im Paket |
| pgvector (Python-Paket) | MIT |
| Uvicorn, Starlette, HTTPX, Jinja2, pypdf | BSD |
| NumPy | BSD-3-Clause, enthaltene Teile unter 0BSD, MIT, Zlib und CC0 |
| python-multipart, SentencePiece, huggingface-hub, hf-xet | Apache 2.0 |
| psycopg und psycopg-binary | LGPL 3.0 |
| certifi | MPL 2.0 |
| tqdm | MPL 2.0 und MIT |
| HTMX | 0BSD (Lizenzdatei der Versionen 1.9.12 und 2.0.0) |

- psycopg (LGPL) wird unverändert als eigenes Paket genutzt und lässt sich austauschen. Der eigene Code bleibt unter MIT. Eine geänderte Fassung müsste mit Quelltext weitergegeben werden.
- certifi und tqdm (MPL) verpflichten nur bei geänderten Dateien; es gibt keine.
- Die Lizenztexte liegen in den Paketordnern unter `.venv` und damit auch im Image.
- PyMuPDF (AGPL) wird nicht verwendet.

**Datenbank, Image und Werkzeuge**

- PostgreSQL und pgvector (Erweiterung): PostgreSQL-Lizenz. Beide laufen beim Anbieter und sind nicht im Image.
- Basis-Image `python:3.13-slim`: Python unter der PSF-Lizenz, dazu Debian-Pakete mit eigenen Lizenzen. Ihre Texte stehen im Image unter `/usr/share/doc`.
- uv (MIT oder Apache 2.0) und Trivy (Apache 2.0) werden nur beim Bauen und Prüfen benutzt.
- Jedes Release enthält eine Stückliste (`sbom.cdx.json`) mit allen Paketen des Images.

**Zu erledigen**

- Vor dem ersten veröffentlichten Image: Lizenz der ONNX-Fassung klären oder die Datei selbst erzeugen.
- Mit der Wahl des Sprachmodells: diese Übersicht und ADR-0006 ergänzen, OP-4 schließen.
- Bei neuen Abhängigkeiten: Lizenz hier eintragen.
