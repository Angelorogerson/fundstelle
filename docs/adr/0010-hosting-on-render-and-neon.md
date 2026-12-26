**ADR-0010: Betrieb auf Render und Neon, Beispielantworten aus Aufzeichnungen**

Stand: 25.12.2026. Status: vorgeschlagen. Offen ist die Speichermessung des ganzen Dienstes. Freie Fragen regelt seit 24.12.2026 [ADR-0016](0016-cloudflare-workers-ai.md).

**Frage**

Wo läuft Fundstelle öffentlich, ohne eigenen Server und für 0 Euro?

**Entscheidung**

- Anwendung als Docker-Image auf Render Free, Datenbank auf Neon Free.
- Fragevektoren rechnet die Anwendung selbst mit ONNX Runtime.
- Beispielfragen beantwortet der Modus `replay` aus Aufzeichnungen. Jede aufgezeichnete Antwort durchläuft dieselbe Belegprüfung wie eine neue.

Erwogen wurden ein Dienst nur mit externer API und ein Video statt eines Dienstes.

**Was sich durch ADR-0016 geändert hat**

Ursprünglich sollten Aufzeichnungen die einzige Quelle für Antworten sein. Jetzt gehen Fragen ohne Aufzeichnung an ein Modell bei Cloudflare. Fällt das weg, ist diese Entscheidung der Notbetrieb: Beispielfragen werden beantwortet, freie Fragen ergeben `no_recording` mit Suchtreffern.

**Messung**

| Was | Ergebnis | Grenze |
|---|---|---|
| Speicherspitze der Suche ohne Webserver (24.12.2026) | 370 MB | 450 MB |
| Speicherspitze des ganzen Dienstes, bis 60 Personen (25.12.2026) | 309 MB | 450 MB |
| Größe des Images (25.12.2026) | 217 MB | keine |
| Kaltstart bis zur ersten Antwort bei 0,1 CPU, ohne Aufwecken durch Render und Neon (25.12.2026) | 25 s | etwa 60 s |

Render Free stellt 512 MB bereit. Die eigene Grenze liegt mit 450 MB darunter.

**Plan B über 450 MB**

- Der ursprünglich erste Schritt, ein int8-Modell, ist verbraucht: Das gewählte Modell ist schon int8 ([ADR-0005](0005-embedding-model.md)).
- Es bleibt, Fragen und Abschnitte mit `bge-m3` bei Cloudflare einzubetten. Dafür fehlt noch ein Adapter.
- Das hätte einen Preis: Recall@5 der hybriden Suche lag mit der hier gemessenen int8-Fassung von bge-m3 bei 0,779 statt 0,837. Außerdem ginge jede Suche an Cloudflare, auch bei Beispielfragen. Schwellen, Bezugswert und Datenschutzerklärung wären neu zu bestimmen.

**Folgen**

- Dienst und Datenbank schlafen bei Nichtnutzung. Was das für Nutzer heißt, steht in [ADR-0017](0017-public-beta.md).
- Render Free bietet keine Shell. Migrationen, Einlesen und Indexieren laufen deshalb von einem eigenen Rechner aus gegen die Datenbank ([Betriebshandbuch](../operations.md)).
- Der Anbieter ist austauschbar: Nötig sind ein Container-Dienst und PostgreSQL mit pgvector.

**Kippt, wenn**

Render oder Neon den kostenlosen Tarif einstellt oder der ganze Dienst dauerhaft über 450 MB braucht.
