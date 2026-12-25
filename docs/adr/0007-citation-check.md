**ADR-0007: Belegprüfung statt Vertrauen in den Prompt**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Wie wird verhindert, dass eine erfundene Aussage oder ein erfundener Beleg ausgegeben wird?

**Entscheidung**

Der Prompt verlangt zu jeder Aussage die Nummern ihrer Quellen, verlassen wird sich darauf nicht. Jede Modellausgabe durchläuft vor der Ausgabe eine regelbasierte Prüfung in `domain/validation.py`:

- Die Ausgabe muss dem Schema entsprechen. Sonst folgt genau ein zweiter Versuch, danach der Zustand `error`.
- Gültig sind nur die Nummern der Abschnitte, die das Modell bekommen hat. Alle anderen werden entfernt.
- Eine Aussage ohne gültigen Beleg wird entfernt und gezählt. Bleibt keine übrig, enthält sich das System.
- Texte werden nicht verändert, Belege nicht ergänzt.

**Verworfen**

- Nur der Prompt: Auch mit klaren Regeln erfinden Modelle gelegentlich Belege, und eine Anweisung in einer Quelle oder Frage kann die Regeln überlagern.
- Prüfung durch ein zweites Modell: kostet einen weiteren Aufruf aus dem Tageskontingent und kann selbst irren.

**Folgen**

- Die Zusage "keine Aussage ohne Beleg" ist eine Eigenschaft des Codes. Ein Test mit zufälligen Modellausgaben prüft sie, unabhängig vom Modell.
- Eine eingeschleuste Anweisung kann keine Aussage ohne Beleg durchbringen. Spitze Klammern in Quellen und Frage werden zusätzlich ersetzt, damit kein Text seinen Block verlässt.
- Aufgezeichnete Antworten durchlaufen dieselbe Prüfung wie frische.

**Grenze**

Geprüft wird, dass der Beleg existiert und dem Modell vorlag, nicht, dass der Abschnitt die Aussage inhaltlich deckt. Das misst die Evaluation.

**Kippt, wenn**

Nie. Höchstens kommen inhaltliche Prüfungen hinzu.
