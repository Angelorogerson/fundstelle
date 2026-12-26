**Betriebshandbuch**

Stand: 25.12.2026. Für eine Person, die den Dienst allein betreibt. Geschrieben vor der ersten Auslieferung: Kein Schritt wurde bisher am echten Dienst geübt. Angaben in `<…>` fehlen noch.

**Im Notfall zuerst prüfen**

In dieser Reihenfolge, jeweils im Browser:

1. `<Adresse des Dienstes>/health`. Bis zu zwei Minuten warten, der Dienst schläft nach einer Pause.
2. `<Adresse des Dienstes>/ready`. Bei 503 eine Minute warten und neu laden, die Datenbank schläft auch.
3. Auf der Seite eine Beispielfrage stellen, danach eine eigene Frage.
4. Statusseiten: [Render](https://status.render.com), [Neon](https://neonstatus.com), [Cloudflare](https://www.cloudflarestatus.com). Liegt es am Anbieter, abwarten.

| Was du siehst | Wahrscheinliche Ursache | Was du tust |
|---|---|---|
| `/health` antwortet erst nach einer Minute | Kaltstart | nichts |
| `/health` antwortet nicht, Render zeigt den Dienst als gesperrt | Stunden oder Datenverkehr des Monats verbraucht | bis Monatsende warten, Ursache suchen (Abschnitt Kostenlose Tarife) |
| Dienst startet immer wieder neu | Einstellung fehlt oder Speicher über 512 MB | Logs in Render lesen; fehlt eine Einstellung, nennt die Meldung sie; nach einem Release zurückrollen |
| `/ready` meldet dauerhaft 503 | Zugangsdaten, Kontingent von Neon oder fehlende Vektoren | Neon-Konsole ansehen, dann `fundstelle index`, zuletzt Datenbank neu aufbauen |
| Beispielfragen gehen, eigene Fragen zeigen den Hinweis auf das Tageskontingent | Tageslimit erreicht oder Notbetrieb eingeschaltet | bis 00:00 UTC warten oder Notbetrieb beenden |
| Eigene Fragen zeigen "Die Antwort konnte gerade nicht erzeugt werden" | Modellanbieter gestört oder Token ungültig | Token prüfen; dauert es länger, Notbetrieb einschalten |
| Tageskontingent ist schon morgens leer | jemand fragt automatisiert | Notbetrieb einschalten, Logs auf viele 429 prüfen |
| Eine Antwort ist falsch | Modell, Suche oder neue Fassung | Paragraf sperren |
| Seit dem letzten Release ist etwas kaputt | Fehler im Release | zurückrollen |

**Einstellungen ändern**

Alles, was schnell gehen muss, ist eine Umgebungsvariable in Render:

1. [Render-Dashboard](https://dashboard.render.com) öffnen, Dienst wählen, links "Environment".
2. Wert ändern.
3. "Save and deploy" wählen. "Save only" ändert am laufenden Dienst nichts.
4. Nach dem Neustart `/ready` und eine Frage prüfen.

Normale Werte im Betrieb:

| Variable | Wert |
|---|---|
| `FUNDSTELLE_ENV` | `production` |
| `FUNDSTELLE_DATABASE_URL` | Neon mit der Rolle `fundstelle_app`, beginnt mit `postgresql+psycopg://`, endet mit `sslmode=require` |
| `FUNDSTELLE_LLM_MODE` | `replay` |
| `FUNDSTELLE_LLM_FALLBACK_MODE` | `openai_compat` |
| `FUNDSTELLE_LLM_API_BASE`, `FUNDSTELLE_LLM_API_MODEL`, `FUNDSTELLE_LLM_API_KEY` | Zugang zu Cloudflare Workers AI |
| `FUNDSTELLE_LLM_DAILY_LIMIT` | `150`, nach der Messung des Modells anpassen |
| `FUNDSTELLE_EMBEDDING_BACKEND` | `onnx` |
| `FUNDSTELLE_RATE_LIMIT_SECRET` | langer Zufallswert, ohne ihn startet der Dienst nicht |
| `FUNDSTELLE_OPERATOR_NAME`, `FUNDSTELLE_OPERATOR_ADDRESS`, `FUNDSTELLE_OPERATOR_EMAIL` | deine Angaben für Impressum und Datenschutzerklärung |
| `FUNDSTELLE_BLOCKED_SECTIONS` | leer |
| `FUNDSTELLE_SENTRY_DSN` | Adresse des Sentry-Projekts |

Alle anderen Variablen behalten den Standard aus `.env.example`.

**Notbetrieb einschalten**

Im Notbetrieb laufen Suche und Beispielantworten weiter, es geht keine Frage an Cloudflare. Er hilft nicht, wenn die Datenbank fehlt.

1. In Render prüfen, dass `FUNDSTELLE_LLM_MODE=replay` gesetzt ist.
2. `FUNDSTELLE_LLM_FALLBACK_MODE` leeren.
3. "Save and deploy".
4. Prüfen: Eine Beispielfrage wird beantwortet. Eine eigene Frage zeigt Suchtreffer und den Hinweis auf das Kontingent. Das ist im Notbetrieb richtig so.
5. Die tägliche Überwachung fragt "Wie oft darf ich eine Prüfung wiederholen?". Gibt es dafür eine Aufzeichnung, bemerkt sie einen Ausfall des Sprachmodells nicht. Gibt es keine, schlägt sie im Notbetrieb fehl; das ist dann kein Ausfall.

Zurück in den Normalbetrieb: `FUNDSTELLE_LLM_FALLBACK_MODE=openai_compat`, "Save and deploy", eigene Frage prüfen.

**Einen Paragrafen sperren**

Für gemeldete oder selbst entdeckte falsche Antworten. Erst sperren, dann die Ursache suchen.

1. `FUNDSTELLE_BLOCKED_SECTIONS` in Render setzen, zum Beispiel `rpo:§23`. Ohne Jahr der Fassung; alle Absätze sind mit gesperrt. Mehrere durch Komma trennen: `rpo:§23,rpo:§27`.
2. "Save and deploy".
3. Prüfen: Eine Frage zu diesem Paragrafen ergibt "Zu diesem Paragrafen wird gerade eine Antwort überprüft". Suche und Originaltext bleiben erreichbar.
4. Ursache klären: Antwort mit dem Originaltext vergleichen, eine Goldfrage für den Fall ergänzen, beheben, messen, ausliefern.
5. Sperre lösen und dieselbe Frage noch einmal stellen.

Offene Meldungen ansehen (sie enthalten nie die Frage):

```
uv run --env-file .env.production fundstelle reports list
```

**Zurückrollen**

Scheitert der Rauchtest nach einem Release, liefert `release.yml` das vorige Image selbst wieder aus. Von Hand, Ziel höchstens 15 Minuten:

1. Render-Dashboard, Dienst, "Deploys".
2. Beim letzten guten Deploy "Rollback" wählen und bestätigen.
3. `/ready`, eine Beispielfrage und eine eigene Frage prüfen.
4. Einstellungen prüfen. Ein Rollback nimmt auch die Umgebungsvariablen des alten Deploys. Eine Sperre oder der Notbetrieb kann dadurch weg sein, obwohl das Dashboard sie noch zeigt.
5. Den Fehler in einem neuen Release beheben. Einen bestehenden Tag nie verschieben.

Grenzen:

- Migrationen dürfen nur ergänzen. Entfernt eine Migration etwas, läuft die vorige Version nicht mehr, und Zurückrollen hilft nicht.
- Images, die Render selbst baut, sind im kostenlosen Tarif nur 7 Tage lang wählbar. Danach den guten Stand als neues Release ausliefern.
- Die Datenbank ändert sich beim Zurückrollen nicht. Läuft die alte Version nicht mit der neuen Struktur, hilft nur der Neuaufbau mit dem Code der alten Version.

Quelle: [Render, Rollbacks](https://render.com/docs/rollbacks), geprüft am 25.12.2026. Wie sich eine geänderte Einstellung nach einem Rollback verhält, in der Notfallübung ausprobieren.

**Datenbank neu aufbauen**

Es gibt keine eigene Sicherung. Alles Wichtige entsteht neu aus dem Repository. Verloren gehen Protokoll, Meldungen, Zähler für Tageslimit und Anfragen. Ziel: höchstens 60 Minuten.

Wurde die Datenbank erst in den letzten 6 Stunden beschädigt, zuerst in der [Neon-Konsole](https://console.neon.tech) die Wiederherstellung auf einen früheren Zeitpunkt versuchen.

Vorbereitung:

- Ein eigener Rechner mit dem Repository auf dem Stand des laufenden Releases. Render bietet im kostenlosen Tarif keine Shell.
- Eine Datei `.env.production` im Hauptordner mit `FUNDSTELLE_DATABASE_URL` (Eigentümerrolle), `FUNDSTELLE_APP_ROLE_PASSWORD` und `FUNDSTELLE_EMBEDDING_BACKEND=onnx`. Git ignoriert sie. Ohne `--env-file .env.production` arbeiten alle Befehle mit der lokalen Datenbank. Eine in der Shell gesetzte Variable gleichen Namens hat Vorrang.
- Ist die alte Datenbank noch lesbar: Meldungen mit `reports list --all` ansehen und notieren.

Schritte:

1. In Neon ein neues Projekt in der Region Frankfurt anlegen. Die Region lässt sich später nicht ändern.
2. Verbindungszeichenkette der Eigentümerrolle in `.env.production` eintragen. Der Anfang muss `postgresql+psycopg://` lauten, Neon zeigt `postgresql://`.
3. Datenbank füllen. Das Skript legt die Tabellen an, liest die Ordnung ein, berechnet die Vektoren und vergleicht alle Abschnitte mit dem Stand im Repository:

```
uv run --env-file .env.production python tools/rebuild_db.py
```

Eine Datenbank mit Inhalt lehnt es ab.

4. Rolle des Dienstes einrichten (Abschnitt Getrennte Rollen):

```
uv run --env-file .env.production fundstelle db app-role
```

5. Kontrolle:

```
uv run --env-file .env.production fundstelle documents
uv run --env-file .env.production fundstelle search "Wie oft darf ich eine Prüfung wiederholen?"
```

`documents` muss `rpo-2026` mit 138 Abschnitten als aktiv zeigen, `search` muss Treffer liefern.

6. `FUNDSTELLE_DATABASE_URL` in Render ersetzen, und zwar durch die Zeichenkette von `fundstelle_app`. "Save and deploy".
7. `/ready`, eine Beispielfrage und eine eigene Frage prüfen.
8. Das GitHub Secret `MIGRATE_DATABASE_URL` durch die neue Zeichenkette der Eigentümerrolle ersetzen.
9. Erst wenn Schritt 7 gelungen ist, das alte Neon-Projekt löschen. Es enthält noch das Protokoll. Das Löschen ist endgültig.

**Getrennte Rollen**

Zwei Rollen greifen auf die Datenbank zu:

| Rolle | Wer sie nutzt | Wo die Zeichenkette steht |
|---|---|---|
| Eigentümerrolle, bei Neon meist `neondb_owner` | Migrationen und alle Befehle von Hand | `.env.production` und GitHub Secret `MIGRATE_DATABASE_URL` |
| `fundstelle_app` | nur der laufende Dienst | `FUNDSTELLE_DATABASE_URL` in Render |

`fundstelle_app` liest Dokumente, Abschnitte und Vektoren. Schreiben darf sie nur in Protokoll, Meldungen und Zähler. Sie kann keine Tabellen anlegen und keine Ordnung ändern. Befehle wie `ingest`, `index` oder `documents activate` scheitern mit ihr.

Einrichten:

1. Ein Passwort erzeugen und in `.env.production` als `FUNDSTELLE_APP_ROLE_PASSWORD` eintragen. Es braucht mindestens 24 Zeichen, nur Buchstaben, Ziffern, `-` und `_`:

```
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

2. `uv run --env-file .env.production fundstelle db app-role` ausführen. Die Tabellen müssen schon da sein.
3. In der Zeichenkette der Eigentümerrolle Name und Passwort durch `fundstelle_app` und das neue Passwort ersetzen. Das Ergebnis gehört in `FUNDSTELLE_DATABASE_URL` bei Render. Das Passwort selbst braucht Render nicht als eigene Variable.

Zu beachten:

- Die Rolle nie in der Neon-Konsole anlegen. Dort bekommt sie fast alle Rechte ([Neon, Rollen](https://neon.com/docs/manage/roles), geprüft am 25.12.2026). Der Befehl erkennt das und bricht ab. Dann die Rolle in der Konsole löschen und den Befehl wiederholen.
- Neue Tabellen: `fundstelle db upgrade` setzt die Rechte nach den Migrationen neu, also auch bei jedem Release.
- Neues Passwort: eintragen, Schritt 2 und 3 wiederholen. Bis Render neu gestartet ist, kann der Dienst keine neue Verbindung öffnen.
- Staging braucht ein eigenes Passwort. Nach dem Anlegen des Neon-Branch dort `fundstelle db app-role` mit einem anderen Wert ausführen.

**Einmal einrichten**

Vor dem ersten Release. Alles davon braucht deine eigenen Konten:

1. GitHub, "Settings", "Environments": Umgebung `production` anlegen und dich als "Required reviewer" eintragen. Fehlt die Umgebung, legt GitHub sie beim ersten Release ohne Freigabe an, und es wird ungefragt ausgeliefert.
2. In dieser Umgebung zwei Secrets setzen:
   - `MIGRATE_DATABASE_URL`: Zeichenkette der Eigentümerrolle bei Neon, Anfang `postgresql+psycopg://`
   - `RENDER_DEPLOY_HOOK`: Adresse aus Render, "Settings", "Deploy Hook"
3. Bei Render einen Dienst aus einem vorhandenen Image anlegen ("Existing Image", `ghcr.io/angelorogerson/fundstelle`), kostenloser Tarif, Region Frankfurt. So läuft genau das geprüfte Image. Das Image entsteht mit dem ersten Tag. Als `FUNDSTELLE_DATABASE_URL` die Zeichenkette von `fundstelle_app` eintragen, nicht die der Eigentümerrolle (Abschnitt Getrennte Rollen).
4. Das Paket `fundstelle` bei GitHub öffentlich schalten, sonst kann Render es nicht laden.
5. "Settings", "Pages": Branch `gh-pages` wählen, sobald das erste Release ihn angelegt hat.
6. Die Repository-Variable `PUBLIC_URL` auf die Adresse des Dienstes setzen. Ohne sie werden Auslieferung und Überwachung übersprungen.

**Rechtstexte freigeben**

Impressum, Datenschutzerklärung und Nutzungshinweise stehen in `data/legal/`. Solange einer davon ein Entwurf ist, startet der Dienst mit `FUNDSTELLE_ENV=production` nicht.

1. Text lesen und die offenen Punkte im letzten Abschnitt klären.
2. Alle übrigen Platzhalter `<…>` ersetzen. Name, Anschrift und E-Mail bleiben stehen, sie kommen aus den Variablen `FUNDSTELLE_OPERATOR_…`. So landet deine Anschrift nicht in der öffentlichen Git-Historie.
3. Die erste Zeile ("Entwurf zur Freigabe …") und den letzten Abschnitt löschen. Das ist die Freigabe.
4. Wie jede Änderung über einen Pull Request und ein Release ausliefern.

**Ein Release ausliefern**

1. Version in `pyproject.toml` und `src/fundstelle/__init__.py` erhöhen und in `CHANGELOG.md` einen Abschnitt `**<Version> …**` anlegen, zum Beispiel `**0.6.0 (15.02.2027)**`. Fehlt er oder passt der Tag nicht zur Version, bricht das Release ab. Pull Request nach `main`, alle Prüfungen grün.
2. Release auf Staging prüfen: lokaler Container mit eigenem Neon-Branch, nie mit der Datenbank des Betriebs.
3. Tag `v*` setzen. `release.yml` prüft, baut das Image, wartet auf deine Freigabe, führt Migrationen aus, liefert aus und macht den Rauchtest.
4. Danach selbst eine eigene Frage stellen und den Bericht auf GitHub Pages mit dem Release-Text vergleichen.

**Ein Schlüssel ist öffentlich geworden**

Zuerst widerrufen, dann aufräumen:

| Schlüssel | Wo erneuern |
|---|---|
| Token von Cloudflare | Cloudflare-Dashboard, altes Token löschen, neues nur mit Recht für Workers AI |
| Passwort von `fundstelle_app` | neues Passwort in `.env.production`, `fundstelle db app-role` ausführen |
| Passwort der Eigentümerrolle | Neon-Konsole, Passwort der Rolle zurücksetzen, danach `.env.production` und das GitHub Secret `MIGRATE_DATABASE_URL` ersetzen |
| Deploy-Hook | Render, "Settings", "Regenerate hook", danach das GitHub Secret `RENDER_DEPLOY_HOOK` ersetzen |
| `FUNDSTELLE_RATE_LIMIT_SECRET` | neuen Zufallswert setzen, die Zähler beginnen neu |

Danach die neuen Werte in Render eintragen, "Save and deploy", die Git-Historie bereinigen und den Vorfall in `docs/security.md` festhalten. Könnten Daten von Personen betroffen sein, sofort prüfen, ob eine Meldung an die Aufsichtsbehörde nötig ist. Art. 33 DSGVO verlangt sie möglichst binnen 72 Stunden, nachdem der Vorfall bekannt wurde.

**Kostenlose Tarife und ihre Grenzen**

Geprüft am 25.12.2026 auf den verlinkten Seiten, noch nicht in den eigenen Konten.

| Dienst | Was frei ist | Was am Limit passiert |
|---|---|---|
| [Render, Web-Dienst](https://render.com/docs/free) | 512 MB, 0,1 CPU; schläft nach 15 Minuten, wacht in etwa einer Minute auf; 750 Stunden im Monat für den ganzen Workspace | alle kostenlosen Dienste im Workspace stehen bis Monatsende |
| [Render, Datenverkehr und Builds](https://render.com/pricing) | 5 GB ausgehend und 500 Build-Minuten im Monat; Logs 7 Tage | ohne Zahlungsmethode: Dienste gesperrt oder keine neuen Builds bis Monatsende; mit Zahlungsmethode: kostet Geld |
| [Neon](https://neon.com/docs/introduction/plans) | 1 GB je Projekt, 100 CU-Stunden und 5 GB Datenverkehr im Monat; schläft nach 5 Minuten; 6 Stunden Rückblick, ein Snapshot | Datenbank steht bis zum nächsten Abrechnungszeitraum; bei vollem Speicher schlagen nur Schreibvorgänge fehl; Daten bleiben erhalten |
| [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) | 10.000 Neurons pro Tag, neu ab 00:00 UTC (1 Uhr im Winter, 2 Uhr im Sommer) | Aufrufe schlagen fehl, keine Kosten im Free-Tarif |
| [Sentry](https://sentry.io/pricing/) | ein Nutzer, 5.000 Fehler im Monat, ein Uptime-Monitor | weitere Fehler werden [nicht angenommen](https://docs.sentry.io/pricing/quotas/) |
| [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | Standard-Runner frei für öffentliche Repositories | nur wenn das Repository privat wird |
| GitHub Pages | frei für öffentliche Repositories (Stand 03.12.2026, nicht erneut geprüft); [weiche Grenze](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) 100 GB im Monat | Abrufe können gebremst werden |

Daraus folgt:

- Den Dienst nie künstlich wach halten. Dauerbetrieb braucht bis zu 744 Render-Stunden und etwa 186 CU-Stunden bei Neon.
- Bei Render keine Zahlungsmethode hinterlegen. Dann sperrt Render, statt Geld zu verlangen.
- `/health` fragt die Datenbank nie ab, sonst hält jede Prüfung Neon wach.
- Liegt ein weiteres Projekt im selben Render-Workspace, teilen sich beide die 750 Stunden (OP-8, offen).
- Das eigene Limit von 150 Aufrufen am Tag liegt unter dem Kontingent von Cloudflare. Rechnerisch reichen 10.000 Neurons je nach Kandidat für 160 bis 1.100 Antworten ([ADR-0016](adr/0016-cloudflare-workers-ai.md)); gemessen ist das noch nicht, und das Modell ist noch nicht gewählt.

Fällt ein Tarif weg:

| Dienst | Sofort | Danach |
|---|---|---|
| Render | Link im README durch Bericht ersetzen | anderer Container-Dienst, das Image bleibt gleich |
| Neon | Dienst anhalten | anderer PostgreSQL-Anbieter mit pgvector, Datenbank neu aufbauen |
| Cloudflare Workers AI | Notbetrieb | anderer OpenAI-kompatibler Anbieter; vorher Modell neu messen, Verträge und Datenschutzerklärung prüfen |
| Sentry | `FUNDSTELLE_SENTRY_DSN` leeren | Logs in Render |
| GitHub Actions | Prüfungen vor jedem Push lokal ausführen | Qualitätsschranke nur bei Änderungen am Kern |

**Überwachung**

- `monitor.yml` ruft viermal täglich `/health` auf und einmal täglich zusätzlich `/ready` und eine freie Frage. Beim zweiten Fehlschlag schlägt der Lauf fehl und GitHub schickt eine E-Mail. Ein Ausfall soll nach höchstens 8 Stunden auffallen.
- In öffentlichen Repositories schaltet GitHub zeitgesteuerte Workflows nach [60 Tagen ohne Aktivität](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) ab. Dann kommt auch keine Warnung mehr.
- Die Nachricht geht an das Konto, das den Zeitplan im Workflow zuletzt geändert hat.
- Fehler im Programm meldet der Dienst an Sentry, sobald `FUNDSTELLE_SENTRY_DSN` gesetzt ist. Ohne die Variable stehen sie nur in den Logs von Render.

**Sentry einrichten**

Beschreibung der Oberfläche nach der Dokumentation von Sentry vom 25.12.2026, noch nicht im eigenen Konto ausprobiert.

1. Bei [sentry.io](https://sentry.io) ein Konto und eine Organisation anlegen. Unter "Data Storage Location" die EU wählen. Das lässt sich [später nicht ändern](https://docs.sentry.io/organization/data-storage-location/).
2. Den Vertrag zur Auftragsverarbeitung annehmen ([Übersicht der Verarbeitungen](legal/verarbeitungen.md)).
3. Ein Projekt für Python anlegen. Seine Adresse (DSN) steht in den Einstellungen des Projekts unter "Client Keys (DSN)". Sie muss [`.ingest.de.sentry.io`](https://docs.sentry.io/security-legal-pii/security/ip-ranges/) enthalten. Sonst speichert die Organisation nicht in der EU: neue Organisation anlegen.
4. In den Einstellungen der Organisation unter "Security & Privacy" das Speichern von IP-Adressen ausschalten. Fundstelle schickt keine, das ist die zweite Sicherung.
5. Unter "Monitors", "Alerts" eine Regel anlegen, die bei jedem neuen Problem eine E-Mail schickt.
6. Den Alarm einmal testen: Die Adresse in `.env.production` eintragen und einen Testfehler schicken.

```
uv run --env-file .env.production fundstelle test-alarm
```

In Sentry muss nach kurzer Zeit `RehearsalError` erscheinen, Umgebung `local`. Dazu kommt die E-Mail. Danach das Problem in Sentry als gelöst markieren, sonst meldet sich der nächste Test nicht mehr.

7. Genau diese Adresse in Render eintragen, "Save and deploy". Ist sie keine gültige Adresse, startet der Dienst nicht und die Meldung nennt die Variable. Einen Tippfehler im Schlüssel bemerkt er nicht.

Was gesendet wird: Art des Fehlers und seiner Ursachen, Stelle im Programm (Datei, Modul, Funktion, Zeile), Anfragekennung, Version, Umgebung und Zeitpunkt. Nicht gesendet werden Frage, Antwort, IP-Adresse, Kopfzeilen, Cookies, die aufgerufene Adresse, der Text der Fehlermeldung und der Name des Servers. Mehr lässt der Code nicht zu, und ein Test prüft es (T-S-11). Aufzeichnung von Abläufen und Logs bleibt aus, auch wenn Sentry sie empfiehlt.

Was ankommt: unerwartete Fehler und Ausfälle der Datenbank. Ein gestörter Modellanbieter oder ein leeres Kontingent ist kein Programmfehler und steht in der Wochenübersicht. Mit der Anfragekennung findest du die Zeile dazu in den Logs von Render.

**Wochenübersicht**

Einmal in der Woche am eigenen Rechner:

```
uv run --env-file .env.production fundstelle stats weekly
```

Sie zeigt die letzten sieben vollen Tage nach UTC: Fragen und Modellaufrufe je Tag, erreichte Tageslimits, Zustände, Gründe der Enthaltungen, Fehler, Zeiten, entfernte Aussagen, häufige Abschnitte und Meldungen nach Grund. Mit `--weeks 4` reicht sie vier Wochen zurück, mit `--json` kommt sie als JSON.

- Fragen und ihre Prüfsummen zeigt sie nie. Bei weniger als fünf Fragen zu einem Abschnitt steht "unter 5", im JSON `null`.
- Die Abschnitte sind die gefundenen, nicht die zitierten. Zitate stehen nicht im Protokoll.
- Aufgezeichnete Beispielantworten zählen mit und brauchen fast keine Zeit. Der Median des Sprachmodells kann deshalb zu gut aussehen.
- Das Tageslimit liest der Befehl aus `.env.production`. Weicht der Wert in Render von 150 ab, `FUNDSTELLE_LLM_DAILY_LIMIT` auch dort eintragen.
- Anfragen, die mit 500 oder 503 enden, stehen nicht im Protokoll, sondern in Sentry.

Einen Workflow gibt es dafür absichtlich nicht. Er bräuchte einen Zugang zur Datenbank bei GitHub, und seine Ausgabe wäre öffentlich wie das Repository.

**Jeden Monat, etwa zwei Stunden (Schätzung)**

- Seite öffnen, eine Beispielfrage und eine eigene Frage stellen, eine Fundstelle öffnen.
- Offene Meldungen ansehen (`reports list`).
- Sentry ansehen.
- Übersicht der letzten vier Wochen ansehen (`stats weekly --weeks 4`): Enthaltungen, Fehler und Tage am Tageslimit.
- Verbrauch ansehen: Render-Stunden (Warnung ab 600), CU-Stunden bei Neon (Warnung ab 80), Neurons bei Cloudflare.
- Prüfen, ob `monitor` unter "Actions" aktiv ist und zuletzt gelaufen ist.
- Pull Requests von Dependabot prüfen und mergen.
- Tarifseiten ansehen und das Prüfdatum in diesem Dokument ändern.

Der Dienst löscht bei jedem Start und danach täglich: Einträge des Protokolls nach 30 Tagen, erledigte Meldungen 30 Tage nach dem Abschluss. Offene Meldungen bleiben, bis `fundstelle reports close NUMMER` sie abschließt. Im Log steht danach `housekeeping_done` mit der Zahl der gelöschten Zeilen, bei einem Fehler `housekeeping_failed`. Von Hand: `uv run --env-file .env.production fundstelle log prune`.

Die Zähler für das Limit je Minute braucht der Dienst nur wenige Minuten. Die erste Frage oder Suche einer neuen Minute löscht die alten. Schläft der Dienst, erledigt das der nächste Start. `monitor.yml` weckt ihn viermal am Tag. Ist `monitor` abgeschaltet und ruft niemand die Seite auf, bleiben die letzten Zähler liegen; dann `log prune` ausführen, der Befehl löscht sie mit.

Fällt die Datenbank aus oder nimmt sie keine Schreibvorgänge an, zählt der Dienst bis zur nächsten Minute im Arbeitsspeicher weiter. Das Limit gilt also trotzdem. Im Log steht dann `rate_counter_failed`.

**Jedes Semester, zu Beginn der Vorlesungszeit, vier bis sechs Stunden (Schätzung)**

- [Übersicht der htw saar](https://www.htwsaar.de/studium-und-lehre/im-studium/gesetze-und-studentische-ordnungen) auf eine neue Fassung prüfen. Suchmaschinen genügen nicht, sie zeigten zuletzt die alte Fassung zuerst.
- Jede Anlaufstelle öffnen und `checked_at` in `data/contacts.yaml` ändern. `fundstelle content check` warnt ab 180 Tagen.
- Angaben in Impressum, Datenschutzerklärung und [Übersicht der Verarbeitungen](legal/verarbeitungen.md) mit den Einstellungen im Betrieb vergleichen.

**Eine neue Fassung ist erschienen**

Frist: 14 Tage. Ist sie bis dahin nicht eingelesen, Notbetrieb einschalten.

1. Am selben Tag den Warnhinweis auf jeder Seite einschalten. Dazu in Render `FUNDSTELLE_NEWER_VERSION_URL` auf die Adresse der neuen Fassung setzen, "Save and deploy".
2. PDF und Quelle in `data/corpus/` ergänzen, neue Kennung `rpo-<Jahr>` vergeben.
3. Lokal mit `ingest --dry-run` prüfen, dann einlesen und mit `sections` ansehen.
4. `data/topics.yaml`, `data/terms.yaml` und Goldstandard anpassen, `content check` und `gold check` ausführen, messen. Ein neuer Bezugswert braucht einen eigenen Commit.
5. Beispielfragen neu aufzeichnen (`fundstelle record`).
6. In der Datenbank des Betriebs mit `ingest --no-activate` einlesen, dann `index`.
7. Release ausliefern und direkt danach `fundstelle documents activate rpo-<Jahr>` ausführen.
8. `FUNDSTELLE_NEWER_VERSION_URL` wieder leeren. Der Warnhinweis verschwindet.

**Wann über Geld zu reden ist**

- Das Tageslimit ist an mehr als 5 Tagen im Monat erreicht, oder es fallen mehr als 600 Render-Stunden an.
- Dann aktuelle Preise einholen und bewusst entscheiden. Ohne Entscheidung wird nichts gebucht.

**Abschalten**

Regel: Fehlt ein Semester lang die Zeit für die Pflege, wird der Dienst abgeschaltet. Veraltete Auskünfte sind schlechter als keine.

1. Hinweis mit Datum ins README, Link auf den Dienst entfernen.
2. `monitor` unter "Actions" abschalten, sonst kommt jeden Tag eine Warnung.
3. Dienst in Render anhalten oder löschen.
4. Projekt in Neon löschen. Damit sind Protokoll, Meldungen und Zähler weg.
5. Token bei Cloudflare löschen, Projekt in Sentry löschen, GitHub Secrets entfernen.

Repository, Berichte und Messungen bleiben. Lokal läuft Fundstelle ohne diese Dienste weiter.

**Belastung**

Gemessen am 25.12.2026 mit `load.yml`, Commit `833ebd1`, [Lauf 51805881300](https://github.com/Angelorogerson/fundstelle/actions/runs/51805881300).

Dieser Lauf fand einen Fehler, der behoben ist: Stellten kurz nach dem Start zwei oder mehr Personen gleichzeitig ihre erste Frage, lud jede Anfrage das Embedding-Modell noch einmal, und der Container wurde wegen Speichermangels beendet. Seitdem lädt es hinter einer Sperre nur einmal. [Lauf 51810979596](https://github.com/Angelorogerson/fundstelle/actions/runs/51810979596) bestätigt das: 2, 5 und 10 Personen direkt nach dem Start, kein Abbruch, mit 0,1 und mit 1 CPU. Die Zeiten unten stammen aus dem ersten Lauf.

Bedingungen:

- Container auf einem Runner von GitHub, begrenzt auf 512 MB und 0,1 CPU wie im kostenlosen Tarif. Das ist nicht Render: Prozessor, Drosselung und Netz können dort anders sein.
- Prozessor bei 0,1 CPU: AMD EPYC 7763 ohne AVX512-VNNI. Bei 1 CPU: Intel Xeon 8573C mit AVX512-VNNI. Die beiden Läufe unterscheiden sich also nicht nur in der CPU-Grenze.
- Datenbank auf demselben Rechner, ohne Begrenzung und immer wach. Neon ist weiter weg und schläft.
- Modus `fake`: Die Antwortzeit des Sprachmodells kommt bei jeder freien Frage dazu.
- Das Anfragelimit war für die Messung praktisch aufgehoben (`FUNDSTELLE_RATE_LIMIT_PER_MIN=1000000`), weil alle Nutzer dieselbe Adresse hatten. Gezählt wurde trotzdem in der Datenbank.
- Anfragen: 20 % Startseite, 50 % Frage, 20 % Abschnitt, 10 % Suche. Bilder, Stile und Skripte wurden nicht geladen.

Antwortzeit einer Frage in Sekunden, nach einer ersten Frage zum Aufwärmen, je Zeile 2 bis 3 Minuten, keine Fehler:

| Personen | Pause zwischen zwei Anfragen | 0,1 CPU, Median | 0,1 CPU, 95 % | 0,1 CPU, längste | 1 CPU, 95 % | Anfragen je Sekunde bei 0,1 CPU |
|---|---|---|---|---|---|---|
| 1 | keine | 0,20 | 0,29 | 0,40 | 0,03 | 7,7 |
| 5 | keine | 1,30 | 1,59 | 1,79 | 0,15 | 5,6 |
| 10 | keine | 2,90 | 3,80 | 4,30 | 0,32 | 4,8 |
| 20 | keine | 6,20 | 7,99 | 9,40 | 0,64 | 4,5 |
| 20 | im Mittel 30 s | 0,07 | 0,25 | 0,36 | 0,03 | 0,7 |
| 40 | im Mittel 30 s | 0,10 | 0,36 | 0,56 | 0,03 | 1,3 |
| 60 | im Mittel 30 s | 0,10 | 0,52 | 1,19 | 0,03 | 2,0 |

| Was | 0,1 CPU | 1 CPU | Grenze |
|---|---|---|---|
| Speicherspitze nach dem Aufwärmen, bis 60 Personen | 309 MB | 312 MB | 450 MB, eigene Grenze |
| Start des Containers bis `/health`, drei Versuche | 15,8 bis 16,4 s | 1,8 bis 6,9 s | keine |
| Start des Containers bis zur ersten Antwort | 24,2 bis 24,6 s | 2,6 bis 7,6 s | etwa 60 s (NFA-16) |
| Größe des Images | 217 MB | 217 MB | keine |

Beim Kaltstart auf Render kommen das Aufwecken durch Render und durch Neon dazu.

Wie viele Personen gleichzeitig:

- Die Rechenleistung reichte in der Messung für 60 Personen, die zwischen zwei Anfragen im Mittel 30 Sekunden lesen. Mehr wurde nicht gemessen.
- Fragen alle ohne Pause, warten 20 Personen etwa 6 bis 9 Sekunden, plus Sprachmodell.
- Im Betrieb greifen andere Grenzen früher: 10 Fragen und Suchen je Minute und Adresse sowie 150 Modellaufrufe am Tag für alle zusammen. Teilen sich viele eine Adresse, zum Beispiel in einem WLAN, gilt das Limit für alle gemeinsam. 20 Personen mit je 8 freien Fragen verbrauchen das Tageslimit.

Ausfälle, geprüft in `load.yml` am Container und in `tests/integration/test_failures.py`:

| Ausfall | Was Nutzer sehen | Danach |
|---|---|---|
| Datenbank fällt aus, auch unter Last, oder fehlt beim Start | Status 503, "Der Dienst ist gerade gestört"; auch Suche und Startseite gehen nicht, `/health` bleibt 200 | ohne Neustart wieder bereit, höchstens 1 s nach dem Start der Datenbank |
| Modell nicht erreichbar, zu langsam oder mit unbrauchbarer Ausgabe | "Die Antwort konnte gerade nicht erzeugt werden", dazu Fundstellen; Suche geht | nächste Frage geht wieder |
| Tageslimit leer | Hinweis auf das Kontingent, dazu Fundstellen; Suche geht | bis 00:00 UTC |
| 20 Personen warten auf ein hängendes Modell | Suche und Seiten gehen für andere weiter | |

Der Container lief bei allen diesen Ausfällen weiter, und die Testfrage stand nie im Log.

Wiederholen: unter "Actions" den Workflow `load` starten, etwa 25 Minuten. `tools/load.py` nimmt nur Adressen auf dem eigenen Rechner an. Den echten Dienst nie so belasten.

**Noch nicht gemessen oder geübt**

| Was | Woher es kommt |
|---|---|
| Kaltstart, Speicher und Antwortzeit auf Render selbst, mit Neon und echtem Modell | nach der ersten Auslieferung |
| Dauer von Zurückrollen und Neuaufbau | Notfallübung, AP-7.15 |
| Neurons je Antwort und daraus das Tageslimit | AP-6.10 und AP-6.11 |
| Prüfung der Tarife in den eigenen Konten | vor der ersten Auslieferung |
| Sentry im eigenen Konto und der Testfehler | vor der ersten Auslieferung |
| Komma als Trennzeichen bei mehreren gesperrten Paragrafen | beim Einbau der Sperre bestätigen |

In der Notfallübung: Dienst anhalten und auf die Nachricht warten, Notbetrieb einschalten, einen Paragrafen sperren, zurückrollen, Datenbank neu aufbauen. Wo du nachdenken musst, dieses Dokument ergänzen.
