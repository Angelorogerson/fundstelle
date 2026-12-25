**ADR-0004: Zerlegung nach Paragraf und Absatz**

Stand: 24.12.2026. Status: angenommen.

**Frage**

Wird eine Ordnung in feste Textfenster oder nach ihrer eigenen Gliederung zerlegt?

**Messung**

Volltextsuche auf 52 beantwortbaren Fragen des Entwicklungsteils:

| Zerlegung | Recall@5 | Recall@10 | MRR@10 |
|---|---|---|---|
| Paragraf und Absatz | 0,56 | 0,69 | 0,45 |
| 800 Zeichen, 100 Überlappung | 0,55 | 0,68 | 0,43 |

Der Unterschied beträgt weniger als eine Frage und ist kein Nachweis für besseres Finden. Ein Fenster zählt schon als Treffer, wenn es die Hälfte des erwarteten Abschnitts enthält, und ist im Mittel länger als ein Absatz.

**Entscheidung**

Zerlegt wird nach Paragraf und Absatz, weil nur so eine Antwort genau die Stelle nennen kann, auf die sie sich stützt. Ein Fenster beginnt mitten im Satz und mischt Absätze. Für die Suche bringt die Gliederung bisher keinen Vorteil.

**Folgen**

- Die Kennung eines Abschnitts bleibt stabil und ist zugleich die Fundstelle.
- Der Vergleich mit Vektorsuche ergab am 24.12.2026 für das gewählte Modell hybrid 0,84 gegen 0,82 bei festen Fenstern und nur mit Vektoren 0,79 gegen 0,83. Die Entscheidung bleibt.
