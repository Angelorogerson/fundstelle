**ADR-0008: Schwellen für die Enthaltung vor dem Sprachmodell**

Stand: 25.12.2026. Status: vorläufig angenommen. Die Goldfragen sind noch nicht von einem Menschen bestätigt.

**Frage**

Wann ist die Suche so schwach, dass das Sprachmodell gar nicht erst gefragt wird?

**Entscheidung**

Ohne genannten Paragrafen enthält sich Fundstelle, wenn beides zutrifft:

- Die beste Ähnlichkeit der Vektorsuche liegt unter 0,88 (`FUNDSTELLE_ABSTAIN_MIN_COS`).
- Die Volltextsuche findet nichts, ihr bester Rangwert liegt unter 0,01 (`FUNDSTELLE_ABSTAIN_MIN_LEX`).

**Messung**

`fundstelle eval calibrate --split dev` mit multilingual-e5-small, 52 beantwortbare und 14 nicht beantwortbare Fragen:

| Schwellen (Ähnlichkeit / Volltext) | richtig enthalten | falsch enthalten |
|---|---|---|
| 0 / 0 | 0 von 14 | 0 von 52 |
| 0,88 / 0,01, gewählt | 2 von 14 | 0 von 52 |
| 0,87 / 0,10, Vorschlag der Regel | 4 von 14 | 2 von 52 |
| 0,88 / 0,10 | 6 von 14 | 3 von 52 |

Nachgemessen am selben Tag mit der ONNX-Datei der Urheber (ADR-0005): Das gewählte Paar liefert dieselben Werte, der Vorschlag der Regel fällt auf 2 bis 3 richtige bei 2 falschen Enthaltungen zurück.

**Warum nicht der Vorschlag der Regel**

Die vorher festgelegte Regel erlaubt bis zu 5 Prozent falsche Enthaltungen und nimmt darunter das Paar mit den meisten richtigen. Davon weicht diese Entscheidung ab:

- Beide falschen Enthaltungen treffen Fragen in Alltagssprache, das sind 2 von 13 dieser Art (15 Prozent). So fragen Studierende. Eine davon lautet: "Darf ich ChatGPT für meine Hausarbeit benutzen?"
- Die Fehler wiegen verschieden schwer. Eine falsche Enthaltung nimmt eine mögliche Antwort endgültig weg. Eine verpasste Enthaltung kann das Sprachmodell noch melden, und Aussagen ohne gültigen Beleg werden danach entfernt.

**Folgen**

- Die Signale trennen schlecht: Beantwortbare Fragen erreichen Ähnlichkeiten von 0,82 bis 0,93, nicht beantwortbare von 0,84 bis 0,88. Die Schwellen fangen nur klare Fälle ab.
- Die Hauptlast der Enthaltung liegt damit beim Sprachmodell. Bei seiner Auswahl zählt der Anteil falscher Antworten auf nicht beantwortbare Fragen besonders (ADR-0016).
- Die Werte gelten nur für dieses Embedding-Modell. Nach einem Wechsel wird neu gemessen.

**Kippt, wenn**

Die Schwellen auf bestätigten oder echten Fragen eine beantwortbare Frage abweisen. Dann werden sie neu bestimmt oder auf 0 gesetzt.
