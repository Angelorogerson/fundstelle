**ADR-0009: Modellfehler als HTTP 200 mit Zustand `error`**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Was antwortet die API, wenn die Suche gelingt, aber das Sprachmodell ausfällt?

**Entscheidung**

HTTP 200 mit `answer_status: error`, einem `error_code` und den Suchtreffern. HTTP-Fehlercodes stehen nur für Fehler der Anfrage oder des ganzen Dienstes. Erwogen wurde HTTP 503.

**Gründe**

- Die gefundenen Stellen helfen auch ohne Antwort weiter. Ein 503 würde sie verwerfen.
- Beim kostenlosen Tarif des Modellanbieters ist ein leeres Tageskontingent ein erwarteter Zustand und keine Störung.

**Fehlercodes**

| `error_code` | Bedeutung |
|---|---|
| `model_unavailable` | keine Verbindung oder Serverfehler beim Anbieter |
| `model_timeout` | keine Antwort innerhalb von `FUNDSTELLE_LLM_TIMEOUT_S` |
| `invalid_model_output` | zweimal keine gültige Ausgabe nach Schema |
| `quota_exhausted` | eigenes Tageslimit oder Kontingent des Anbieters erreicht |
| `no_recording` | Wiedergabe ohne passende Aufzeichnung und ohne Ausweichmodus |

Ist die Datenbank nicht erreichbar, gibt es keine Treffer. Dann bleibt es bei HTTP 503.

**Folgen**

- Wer die API nutzt, muss `answer_status` auswerten. Der Statuscode allein genügt nicht.
- Die Oberfläche zeigt Fundstellen zum Selbstlesen statt einer Fehlerseite.
- Eine Überwachung, die nur Statuscodes liest, bemerkt einen Ausfall des Modells nicht. Der Rauchtest prüft deshalb den Inhalt der Antwort.

**Kippt, wenn**

Fundstelle vor allem von Programmen genutzt wird, die nur Statuscodes auswerten.
