**ADR-0012: Exakte Vektorsuche statt HNSW**

Stand: 24.12.2026. Status: angenommen.

**Frage**

Braucht die Vektorsuche einen Näherungsindex?

**Entscheidung**

Nein. Jede Frage wird mit allen Vektoren der gültigen Fassungen verglichen.

**Gründe**

- Das Ergebnis ist vollständig und hängt nicht von Indexparametern ab.
- Die Vektorsuche dauerte in der CI im 95. Perzentil 7 ms, einschließlich der Berechnung des Fragevektors.

**Kippt, wenn**

Die Vektorsuche allein im 95. Perzentil mehr als 100 ms braucht.
