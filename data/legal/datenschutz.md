Entwurf zur Freigabe durch den Betreiber, noch nicht veröffentlicht. Er ersetzt keine Rechtsberatung. Diese Zeile und der letzte Abschnitt entfallen auf der Seite.

**Datenschutzerklärung**

Stand: `<Datum der Freigabe>`

**Das Wichtigste in Kürze**

- Du musst nichts über dich verraten. Bitte gib keine persönlichen Daten ein.
- Deine Frage wird verarbeitet, um sie zu beantworten. Fundstelle speichert ihren Text nicht.
- Eigene Fragen gehen zur Beantwortung an Cloudflare. Beispielfragen nicht.
- Deine IP-Adresse speichert Fundstelle nicht. Zur Begrenzung von Anfragen entsteht daraus ein täglich wechselnder Hash, der nach höchstens 24 Stunden gelöscht wird.
- Es gibt keine Cookies, keine Konten und kein Tracking.

**Verantwortlich**

- `<Name>`
- `<Anschrift>`
- E-Mail: `<E-Mail>`

**Was mit deiner Frage geschieht**

1. Die Frage geht verschlüsselt an den Server von Fundstelle.
2. Der Server sucht damit in der Datenbank passende Stellen der Ordnung.
3. Passt eine aufgezeichnete Beispielantwort, wird sie verwendet. Dann verlässt die Frage Server und Datenbank nicht.
4. Sonst schickt der Server die Frage zusammen mit den gefundenen Stellen an Cloudflare Workers AI. Dort erzeugt ein Sprachmodell die Antwort. Cloudflare erhält die Anfrage vom Server, nicht von deinem Gerät. Deine IP-Adresse wird nicht mitgeschickt.
5. Der Server prüft die Fundstellen und zeigt dir die Antwort. Den Text der Frage speichert Fundstelle nicht.

Laut Cloudflare werden Inhalte nicht zum Training von KI-Modellen genutzt und nach der Antwort nicht aufbewahrt ([Angaben des Anbieters](https://developers.cloudflare.com/workers-ai/platform/data-usage/)).

Eine Frage kann ungewollt etwas über dich verraten, zum Beispiel eine Krankheit oder eine Schwangerschaft. Frag deshalb nach der Regel und nicht nach deinem Fall.

Nutzt du die reine Suche, steht dein Suchbegriff in der Adresse der Seite und damit im Verlauf deines Browsers.

**Was gespeichert wird**

| Was | Wozu | Wie lange |
|---|---|---|
| Protokoll je Anfrage: Zeitpunkt, Anfragekennung, Prüfsumme und Länge der Frage, Betriebsart, Ergebnis oder Fehlerart, gefundene Abschnitte, Dauer, Name des Modells | Fehler finden, Qualität und Auslastung beobachten | 30 Tage |
| Hash aus IP-Adresse und Tagesdatum, dazu Minute und Zahl der Anfragen | Schutz vor massenhaften Anfragen | höchstens 24 Stunden |
| Meldung zu einer Antwort: Zeitpunkt, Anfragekennung, Grund, Ergebnis, gefundene Abschnitte, Name des Modells | falsche Antworten beheben | bis sie bearbeitet ist, danach 30 Tage |
| Zahl der Aufrufe des Sprachmodells je Tag, ohne Bezug zu Personen | Tageslimit einhalten | ohne Frist, weil kein Bezug zu Personen besteht |

- Aus der Prüfsumme lässt sich der Text der Frage nicht zurückrechnen. Wer den genauen Wortlaut schon kennt, könnte aber erkennen, dass diese Frage gestellt wurde.
- Den Hash der IP-Adresse schützt ein geheimer Schlüssel. Weil das Datum eingeht, lassen sich verschiedene Tage nicht verknüpfen.
- Eine Meldung enthält weder deine Frage noch einen freien Text.

**Wer Daten erhält**

| Dienst | Anbieter | Wofür | Was dort ankommt | Ort |
|---|---|---|---|---|
| Render | Render Services, Inc., USA | Betrieb des Servers | Verbindungsdaten wie IP-Adresse und Zeitpunkt, Inhalt der Anfrage während der Verarbeitung, technische Meldungen des Servers ohne Fragetext | `<Region des Servers, vorgesehen: Frankfurt>` |
| Neon | Databricks, Inc., USA | Datenbank | die Frage während der Suche, die oben genannten gespeicherten Daten; Verbindungen kommen vom Server, nicht von dir | `<Region der Datenbank, vorgesehen: Frankfurt>` |
| Cloudflare Workers AI | Cloudflare, Inc., USA | Antwort auf eigene Fragen | die Frage und die gefundenen Stellen der Ordnung | `<Ort der Verarbeitung, offen>` |
| Sentry | Functional Software, Inc., USA | Fehlerberichte | technische Angaben zum Fehler, ohne Frage, IP-Adresse und Kopfzeilen | `<Speicherort, bei der Anmeldung zu wählen>` |

Die Anbieter haben ihren Sitz in den USA. Auch bei einem Serverstandort in der EU können Daten dorthin übermittelt werden. Grundlage für die Übermittlung: `<Grundlage je Anbieter, zum Beispiel EU-US Data Privacy Framework oder Standardvertragsklauseln>`.

**Rechtsgrundlage**

`<Rechtsgrundlage, ungeprüfter Vorschlag: Art. 6 Abs. 1 Buchst. f DSGVO>`. Fundstelle verarbeitet die Daten, um Fragen zu beantworten, den Dienst vor Missbrauch zu schützen und Fehler zu beheben.

**Wenn du eine E-Mail schreibst**

Dann werden deine E-Mail-Adresse und der Inhalt genutzt, um dir zu antworten. Die E-Mail wird gelöscht, sobald sie nicht mehr gebraucht wird, spätestens nach `<Frist für E-Mails>`. Anbieter des Postfachs: `<E-Mail-Anbieter>`.

**Deine Rechte**

- Du hast nach der DSGVO das Recht auf Auskunft, Berichtigung, Löschung und Einschränkung der Verarbeitung.
- Du kannst einer Verarbeitung widersprechen, die auf einem berechtigten Interesse beruht.
- Schreib dafür an `<E-Mail>`. Fundstelle weiß nicht, welche gespeicherten Einträge zu dir gehören. Eine Auskunft ist deshalb meist nur möglich, wenn du die Anfragekennung nennst.
- Du kannst dich bei einer Datenschutzaufsicht beschweren, zum Beispiel bei: `<zuständige Aufsichtsbehörde>`.

**Was du sonst wissen solltest**

- Du bist nicht verpflichtet, Daten anzugeben. Ohne eine Frage gibt es nur keine Antwort.
- Es gibt keine Profile und keine automatisierten Entscheidungen über dich.
- Schriften, Skripte und Bilder kommen vom Server von Fundstelle. Erst wenn du einen Link anklickst, erhält eine andere Seite Daten von dir.

**Vor der Freigabe zu klären (nicht veröffentlichen)**

- Ort der Verarbeitung bei Cloudflare (OP-7): Die geprüften Seiten nennen keinen. Laut [Übersicht zur Datenlokalisierung](https://developers.cloudflare.com/data-localization/compatibility/) ist Workers AI nicht mit "Regional Services" nutzbar (geprüft am 25.12.2026). Bleibt der Punkt offen, startet der Dienst ohne freie Fragen, und alle Sätze zu Cloudflare entfallen.
- Rechtsgrundlage: Der Vorschlag ist nicht geprüft. Gesondert zu prüfen sind Fragen mit Gesundheitsangaben (Art. 9 DSGVO).
- Meldungen und Tageszähler: Die Fristen in der Tabelle sind ein Vorschlag. So ist die Anwendung seit dem 25.12.2026 gebaut.
- Rechtsgrundlage der Übermittlung, Regionen und Annahme der Verträge: siehe [Übersicht der Verarbeitungen](../../docs/legal/verarbeitungen.md).
- Aufsichtsbehörde: richtet sich nach dem Sitz des Verantwortlichen.
- Jede Aussage dieses Textes gegen die fertige Anwendung prüfen. Die Prüfliste steht in der [Übersicht der Verarbeitungen](../../docs/legal/verarbeitungen.md).
