**ADR-0013: Server-gerenderte Oberfläche mit Jinja2 und HTMX**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Bekommt Fundstelle eine eigene Frontend-Anwendung?

**Entscheidung**

Nein. Der Server erzeugt die Seiten mit Jinja2, HTMX lädt Antworten und Abschnitte nach. HTMX wird mit ausgeliefert, einen Build-Schritt gibt es nicht. Erwogen wurden React und Vue als eigene Anwendung.

**Gründe**

- Die Oberfläche besteht im Kern aus einem Formular und einem Ergebnis.
- Es gibt kein zweites Projekt mit eigenen Abhängigkeiten, eigenem Build und eigener Auslieferung.
- Ohne fremde Quellen und ohne eingebettete Skripte ist eine strenge Content Security Policy möglich.

**Folgen**

- Das Formular funktioniert auch ohne JavaScript, dann lädt die ganze Seite neu.
- Der Browser ruft beim Laden der Seite nur Fundstelle auf und keinen weiteren Anbieter.
- Aufwendige Bedienung im Browser wäre mit diesem Aufbau umständlich.
