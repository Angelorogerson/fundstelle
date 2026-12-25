**ADR-0017: Öffentliche Beta ohne Verfügbarkeitszusage**

Stand: 25.12.2026. Status: angenommen am 24.12.2026.

**Frage**

Was darf ein Dienst versprechen, der 0 Euro kosten soll und dessen Hosting der Anbieter selbst nicht für Produktion empfiehlt?

**Entscheidung**

Fundstelle ist eine öffentliche Beta mit sichtbarem Hinweis und ohne Zusage zur Verfügbarkeit. Sicherheit, Datenschutz, Tests, Zurückrollen und Überwachung werden trotzdem vollständig umgesetzt. Erwogen wurden ein bezahlter Tarif und das Wachhalten durch regelmäßige Abrufe.

**Gründe gegen das Wachhalten**

Geprüft am 25.12.2026:

- Render: Dauerbetrieb braucht bis zu 744 von 750 Stunden im Monat, und diese teilen sich alle kostenlosen Dienste im Workspace ([Tarif](https://render.com/docs/free)).
- Neon: Eine dauernd wache Datenbank braucht bei 0,25 CU etwa 186 von 100 verfügbaren CU-Stunden ([Tarif](https://neon.com/docs/introduction/plans)).

**Folgen**

- Der erste Aufruf nach einer Pause kann etwa eine Minute dauern. Die Seite sagt das an.
- Ist ein Kontingent verbraucht, steht der Dienst unter Umständen bis zum Monatsende. Was dann zu tun ist, steht im [Betriebshandbuch](../operations.md).
- Ein Ausfall soll nach spätestens 8 Stunden gemeldet werden. Das ist ein Ziel für den Betreiber und keine Zusage an Nutzer.

**Kippt, wenn**

Das Tageslimit an mehr als 5 Tagen im Monat erreicht wird oder mehr als 600 Render-Stunden anfallen, und der Betreiber einem bezahlten Tarif zustimmt.
