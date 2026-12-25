**ADR-0015: Kuratierte Inhalte getrennt von belegten Aussagen**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Studierende brauchen mehr als die Regel: Wer hilft weiter, was bedeutet ein Fachbegriff, welche Lebenslage passt? Das steht meist nicht in der Ordnung. Woher kommt es?

**Entscheidung**

- Lebenslagen, Begriffe und Anlaufstellen stehen in `data/topics.yaml`, `data/terms.yaml` und `data/contacts.yaml`. Ein Mensch pflegt sie, jede Änderung ist im Repository sichtbar.
- Feste Regeln ordnen sie einer Antwort zu. Das Sprachmodell erzeugt sie nie.
- Die Oberfläche trennt sie durch Überschrift und Vermerk ("Nicht aus der Ordnung, gepflegt am …") von belegten Aussagen.
- Die Art einer Aussage, zum Beispiel Frist oder Bedingung, liefert das Modell. Sie ändert weder Text noch Beleg.

Erwogen wurden freie Ergänzungen durch das Sprachmodell und die Aufnahme von Webseiten der Beratungsstellen in den Bestand.

**Gründe**

- Ergänzt das Modell frei, gilt "mit Beleg oder gar nicht" nicht mehr.
- Webseiten im Bestand stünden gleichrangig neben der Ordnung, obwohl sie nichts regeln.

**Messung**

Noch keine. Vorgesehen ist ein Nutzertest mit der Frage, ob die Teilnehmenden erkennen, was aus der Ordnung stammt.

**Folgen**

- Die Dateien müssen jedes Semester geprüft werden ([Betriebshandbuch](../operations.md)).
- Die Hinweise sind für gleiche Eingaben immer gleich und ohne Modell testbar.

**Kippt, wenn**

Der Nutzertest zeigt, dass kuratierte Inhalte mit belegten Aussagen verwechselt werden. Dann wird die Trennung verstärkt und nicht aufgegeben.
