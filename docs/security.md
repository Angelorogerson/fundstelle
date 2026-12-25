**Sicherheit**

Stand: 25.12.2026. Geprüft am Code und mit Attrappen, noch nicht am ausgelieferten Dienst. Schwachstellen bitte so melden, wie es in `SECURITY.md` steht.

**Was geschützt wird**

- Richtigkeit: Keine Aussage ohne Beleg erreicht die Seite.
- Vertraulichkeit: Fragen können Persönliches verraten. Sie stehen in keinem Log und nicht in der Datenbank.
- Schlüssel und Zugangsdaten.
- Verfügbarkeit: Der Dienst hat 512 MB Speicher und ein kleines Tageskontingent für freie Fragen.
- Dokumente, Goldstandard und Bezugswert der Evaluation.

Es gibt keine Konten, keine Cookies und keine Rechte, die jemand übernehmen könnte. Das Sprachmodell hat keine Werkzeuge und keine Schreibrechte.

**Angriffe, Schutz und Nachweis**

| Angriff | Schutz | Test |
|---|---|---|
| Anweisung in der Frage | Frage steht als Text in ihrem Block, spitze Klammern werden ersetzt; Aussagen ohne gültigen Beleg fallen weg | `unit/test_injection.py` (T-S-01) |
| Versteckter Text in einem PDF, falscher Quellenblock | wie oben, nach dem echten Einlesen | `unit/test_injection.py`, `integration/test_security.py` (T-S-02, T-S-03) |
| Überlange, binäre oder falsch kodierte Eingaben | höchstens 64 KiB je Anfrage und 500 Zeichen je Frage; gepackte Daten werden nicht entpackt | `api/test_hostile_requests.py`, `web/test_hostile_requests.py` (T-S-04) |
| Text, der einen regulären Ausdruck lähmt | Ausdrücke ohne mehrdeutige Wiederholung | `unit/test_patterns.py` |
| Skript in Frage, Antwort oder Dokument | Jinja2 maskiert alles, die CSP verbietet Code in der Seite | `web/test_escaping.py` (T-S-05) |
| Seite in einem fremden Rahmen | `frame-ancestors 'none'` auf jeder Antwort, auch bei Fehlern | `web/test_security_headers.py` (T-S-06) |
| Fremde Website schickt Fragen oder Meldungen über ihre Besucher | `POST /ask` und `POST /reports` lehnen `Sec-Fetch-Site: cross-site` ab; die API nimmt nur JSON und erlaubt keine fremde Herkunft | `web/test_cross_site.py` |
| Lesen von Logs | Logzeilen ohne Frage, Adresse, Schlüssel und Fehlertext | `api/test_private_logs.py`, `api/test_requests.py` (T-S-07), `integration/test_query_log.py` |
| SQL in Suchbegriffen | Werte gehen nur als Parameter an die Datenbank | `unit/test_sql_injection.py`, `integration/test_security.py` (T-S-08) |
| Massenanfragen | 10 Anfragen je Minute und Adresse, ein IPv6-Netz (/64) zählt als eine Adresse; Tageslimit für das Modell | `api/test_rate_limit.py`, `api/test_client_address.py`, `unit/test_llm_openai_compat.py` |
| Gefälschte Absenderadresse | `CF-Connecting-IP` geht vor `X-Forwarded-For`; ohne Proxy zählt nur die Verbindung | `api/test_rate_limit.py` |
| Gefälschter Host, Pfade aus `/static` heraus | keine Umleitung aus dem Host-Header, nur Dateien aus dem Ordner | `web/test_addresses.py` |
| Zeilenumbruch in `X-Request-ID` | nur 8 bis 64 Zeichen aus `A-Za-z0-9_-`, sonst eine neue Kennung | `api/test_hostile_requests.py` |
| Dienst ruft fremde Adressen auf | Adressen nur aus den Einstellungen, Umleitungen werden nicht befolgt | `unit/test_outgoing_requests.py` |
| Übernommener Dienst ändert Dokumente | eigene Datenbankrolle mit Mindestrechten | `integration/test_app_role.py` (T-S-10) |
| Frage gelangt zu Sentry | gemeldet werden nur Art und Ort eines Fehlers | `api/test_error_reports.py` (T-S-11) |
| Schlüssel im Repository | gitleaks über die ganze Historie in der CI; Aufzeichnungen ohne Kopfzeilen | Job `secrets`, `unit/test_recording.py` |
| Lücke in einer Bibliothek oder im Image | Lockfile, Dependabot, Trivy | `image.yml` |

Alle Testdateien liegen unter `tests/`. Zusätzlich schickt `tests/contract` in der CI erzeugte Anfragen an alle Adressen der API und vergleicht die Antworten mit `/openapi.json` (T-A-12).

**Offene Punkte**

- Ein Modell kann eine falsche Aussage mit einem echten Abschnitt belegen. Das erkennt keine Prüfung, nur die Evaluation misst es. Wer den Beleg öffnet, sieht den Abschnitt, auch versteckten Text aus dem PDF. Deshalb nur Dokumente aus amtlicher Quelle einlesen und die Abschnitte vorher ansehen.
- Eine einzige Adresse kann das Tageslimit von 150 Aufrufen in 15 Minuten verbrauchen, mit ungültigen Modellausgaben schneller, weil dann zweimal gefragt wird. Beispielfragen und Suche laufen weiter. Abhilfe wäre ein Tagesanteil je Adresse.
- `/`, die Rechtsseiten, `/ready`, `/sections/…`, `/api/v1/documents` und `/api/v1/sections/…` fragen die Datenbank ab und haben kein Limit. Massenanfragen darauf belasten sie und halten sie wach.
- Suchbegriffe stehen bei `GET /search` in der Adresse, also im Browserverlauf und vielleicht in Protokollen des Hosters. Fragen an das Modell stehen nicht dort.
- `FUNDSTELLE_LLM_API_BASE` darf mit `http://` beginnen. Schlüssel und Frage gingen dann unverschlüsselt durchs Netz. Immer `https://` eintragen.
- Seite und Fragment haben dieselbe Adresse und unterscheiden sich nur durch `Vary: HX-Request`. Cloudflare speichert HTML von sich aus nicht zwischen, beachtet diese Angabe aber ohne eigene Regel auch nicht ([Cloudflare](https://developers.cloudflare.com/cache/concepts/cache-control/), geprüft am 25.12.2026). Wer dort das Zwischenspeichern der Seiten einschaltet, muss `Vary` mit einstellen.
- `X-Request-ID` wählt der Absender. Zwei Anfragen können dieselbe Kennung tragen; als Beweis taugt sie nicht.
- Browser ohne `Sec-Fetch-Site` und eigene Programme werden bei `POST /ask` und `POST /reports` nicht abgewiesen. Für sie bleibt das Limit je Adresse.

**Nach der ersten Auslieferung prüfen**

1. Elfmal in einer Minute suchen, jedes Mal mit einem anderen erfundenen Wert in `CF-Connecting-IP` und `X-Forwarded-For`. Die elfte Antwort muss 429 sein. Sonst lässt sich das Limit umgehen.
2. Die Header der Startseite und einer Fehlerseite ansehen, auch `Strict-Transport-Security`.
3. In den Logs von Render nach einer gestellten Frage suchen.

**Vorfälle**

Bisher keine. Je Vorfall ein Absatz: Datum, was geschehen ist, welche Schlüssel oder Daten betroffen waren, was getan wurde, was sich seitdem geändert hat. Keine Schlüssel und keine Namen eintragen. Das Vorgehen steht in `docs/operations.md`.
