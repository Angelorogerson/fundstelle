Entwurf zur Freigabe durch den Betreiber. Er ersetzt keine Rechtsberatung. Der Text ist eine Arbeitsunterlage und nicht für die Seite gedacht.

**Übersicht der Verarbeitungen**

Stand: 25.12.2026, nach der Spezifikation und vor der ersten Auslieferung. Aufgebaut in Anlehnung an Art. 30 DSGVO; ob eine Pflicht zu einem Verzeichnis besteht, ist nicht geprüft.

- Verantwortlich: `<Name>`, `<Anschrift>`, `<E-Mail>`
- Betroffene: Personen, die die Seite oder die API nutzen; Personen, die eine E-Mail schreiben
- Besondere Kategorien: nicht erfragt, können aber in einer Frage stehen, zum Beispiel eine Krankheit

**Verarbeitungen**

| Nr. | Zweck | Daten | Wo | Löschung |
|---|---|---|---|---|
| V-1 | Frage beantworten | Fragetext | Server bei Render, Suche in der Datenbank bei Neon | nicht gespeichert |
| V-2 | Eigene Fragen beantworten | Fragetext, gefundene Abschnitte | Cloudflare Workers AI | laut Anbieter nach der Antwort nicht aufbewahrt |
| V-3 | Protokoll für Fehler und Qualität | Zeitpunkt, Anfragekennung, SHA-256 und Länge der Frage, Betriebsart, Zustand, Fehlercode, fünf beste Abschnitte, Zahl entfernter Aussagen, Zeiten, Modell, Prompt-Version | Tabelle `query_log`, Neon | 30 Tage |
| V-4 | Anfragen begrenzen | HMAC-SHA-256 aus IP-Adresse und Tagesdatum, Minute, Zahl der Anfragen | Tabelle `rate_counters`, Neon | höchstens 24 Stunden |
| V-5 | Falsche Antworten beheben | Zeitpunkt, Anfragekennung, Grund, Ergebnis, Abschnitte, Modell, Prompt-Version | Tabelle `answer_reports`, Neon | 30 Tage nach der Bearbeitung |
| V-6 | Tageslimit einhalten | Tag, Anbieter, Zahl der Aufrufe; kein Personenbezug | Tabelle `llm_usage`, Neon | keine, weil ohne Personenbezug |
| V-7 | Seite ausliefern | IP-Adresse und weitere Verbindungsdaten | Render | nach den Bedingungen des Anbieters |
| V-8 | Technische Meldungen des Servers | Anfragekennung, Zustand, Zeiten; kein Fragetext, keine IP-Adresse | Logs bei Render | [7 Tage](https://render.com/pricing) (geprüft am 25.12.2026) |
| V-9 | Fehlerberichte | Art und Ort des Fehlers im Code, Zeitpunkt, Anfragekennung, Version, Umgebung; keine Inhalte der Anfrage, keine IP-Adresse, keine Kopfzeilen | Sentry | nach Tarif, laut [Preisseite](https://sentry.io/pricing/) 30 Tage Rückblick |
| V-10 | E-Mails beantworten | Adresse und Inhalt | `<E-Mail-Anbieter>` | `<Frist für E-Mails>` |

Nicht verarbeitet werden Konten, Cookies, Standortdaten, Zahlungsdaten und Daten für Werbung oder Statistikdienste.

**Dienste und Verträge**

Angaben von den Seiten der Anbieter, abgerufen am 25.12.2026. Kein Vertrag wurde bisher geprüft oder angenommen (AP-7.12).

| Dienst | Vertragspartner | Unterlage | Ort und Übermittlung | Angenommen am |
|---|---|---|---|---|
| Render | Render Services, Inc., USA | [DPA](https://render.com/dpa), Teil der Nutzungsbedingungen; Unterauftragnehmer unter [render.com/trust](https://render.com/trust) | Region Frankfurt wählbar, später [nicht änderbar](https://render.com/docs/regions); laut DPA Verarbeitung vor allem in den USA, gestützt auf Data Privacy Framework, ersatzweise Standardvertragsklauseln | `<Datum>` |
| Neon | Databricks, Inc., USA (Mutter von Neon, LLC) | [DPA](https://neon.com/dpa); Unterauftragnehmer bei [Databricks](https://www.databricks.com/legal/databricks-subprocessors) | Region [Frankfurt](https://neon.com/docs/introduction/regions) wählbar, später nicht änderbar; auf der geprüften Seite nichts zur Übermittlung in andere Länder | `<Datum>` |
| Cloudflare Workers AI | Cloudflare, Inc., USA | [DPA](https://www.cloudflare.com/cloudflare-customer-dpa/); laut [Nutzungsbedingungen](https://www.cloudflare.com/terms/), Abschnitt 6.1, einbezogen, wenn Inhalte Daten europäischer Personen enthalten | Ort nicht genannt (OP-7); Data Privacy Framework, ersatzweise Standardvertragsklauseln | `<Datum>` |
| Sentry | Functional Software, Inc., USA | [DPA](https://sentry.io/legal/dpa/), elektronisch anzunehmen | [Speicherung in Frankfurt](https://docs.sentry.io/organization/data-storage-location/) nur beim Anlegen der Organisation wählbar; Konto- und Nutzungsdaten bleiben in den USA; Data Privacy Framework, ersatzweise Standardvertragsklauseln | `<Datum>` |

GitHub baut und liefert die Software aus, veröffentlicht Berichte und prüft die Erreichbarkeit. Daten von Nutzern der Seite gehen nicht dorthin.

**Außerhalb des Dienstes**

- Fragensammlung (AP-2.8): anonym, ohne Angaben zur Person. Fragen werden vor der Aufnahme verallgemeinert, die ursprünglichen Einträge danach gelöscht. Werkzeug: `<Formular oder Zettel>`.
- Nutzertest (AP-6.8): freiwillig, mit Einwilligung, nur Notizen unter einer Kennung, keine Aufnahmen.
- Geschlossener Pilot (AP-8.8): freiwillige Rückmeldungen ohne Namen. Werkzeug: `<Formular>`.

**Vor der Freigabe an der fertigen Anwendung prüfen**

Die Texte versprechen Dinge, die der Code einhalten muss. Jeder Punkt braucht einen Nachweis:

- Netzwerkprotokoll des Browsers: Beim Laden und Fragen wird nur die eigene Adresse aufgerufen, keine Antwort setzt ein Cookie.
- Sentry: Laut [Dokumentation](https://docs.sentry.io/platforms/python/data-management/data-collected/) schickt das Python-SDK von sich aus Suchparameter, Inhalt der Anfrage, Kopfzeilen und Werte lokaler Variablen mit, je nach Einbindung auch die IP-Adresse. Alles davon muss ausgeschaltet sein, sonst stehen Fragen in Fehlerberichten (T-S-11).
- Zugriffsprotokoll des Webservers: uvicorn schreibt im Normalfall IP-Adresse und Adresse mit Suchparametern ins Log. Es muss aus sein oder beides weglassen.
- Log-Stufe im Betrieb ist `INFO`. Auf `DEBUG` darf laut Architektur der Anfang einer Frage im Log stehen.
- Löschfristen gelten auch, wenn der Dienst schläft. Gelöscht wird bei jedem Start und danach täglich. `monitor.yml` weckt den Dienst viermal am Tag; läuft der Workflow nicht, können Einträge in `rate_counters` älter als 24 Stunden werden.
- Reine Suche: Der Suchbegriff steht in der Adresse. Prüfen, ob Render vollständige Adressen aufzeichnet.
- Tabellen `query_log` und `answer_reports` enthalten nach einer Testfrage deren Text nicht (T-I-14, T-I-19).
- Der Hinweis auf Cloudflare steht vor der ersten Frage und passt zur eingestellten Betriebsart.

**Offen**

- OP-7: Wo Cloudflare die Fragen verarbeitet und ob die Unterlagen für Nutzer im EWR genügen. Bleibt es offen, startet der Dienst ohne freie Fragen, V-2 entfällt.
- Rechtsgrundlage und Umgang mit Gesundheitsangaben in Fragen.
- Löschfrist für V-10. Die Fristen für V-5 und V-6 sind ein Vorschlag und so gebaut.
- OP-3: Reicht der Speicher bei Render nicht, würden auch Suchanfragen und Beispielfragen zur Berechnung der Vektoren an Cloudflare gehen ([ADR-0010](../adr/0010-hosting-on-render-and-neon.md)). Dann sind alle Texte zu ändern.
- OP-4: Lizenz des Sprachmodells. Sie betrifft nicht den Datenschutz, muss aber vor der Veröffentlichung der Aufzeichnungen geklärt sein.
