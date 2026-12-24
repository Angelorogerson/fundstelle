**Hybride Suche: Messung und Fehleranalyse**

Stand: 24.12.2026. Entwicklungsteil, 52 beantwortbare Fragen, Goldstandard noch nicht von einem Menschen bestätigt.

**Ergebnis mit multilingual-e5-small**

| Verfahren | Recall@5 | Recall@10 | MRR@10 | nah am Wortlaut | Alltagssprache | mehrere Abschnitte |
|---|---|---|---|---|---|---|
| Volltext | 0,56 | 0,69 | 0,45 | 0,83 | 0,15 | 0,67 |
| Vektor | 0,79 | 0,87 | 0,73 | 0,96 | 0,69 | 0,78 |
| hybrid, Volltextgewicht 0,5 | 0,84 | 0,90 | 0,65 | 1,00 | 0,69 | 0,83 |

Die letzten drei Spalten zeigen Recall@5 je Fragenart. Hybrid findet mehr, setzt den besten Abschnitt aber seltener auf Platz 1 als die Vektorsuche allein.

**Gewicht der Volltextsuche**

Mit gleichem Gewicht (1,0) lag Recall@5 bei 0,80. Zwischen 0,3 und 0,7 lag er unverändert bei 0,84. Gewählt ist 0,5, die Mitte dieses Bereichs.

**Fragen mit Recall@5 unter 1**

| Frage | Fehlender Abschnitt | Rang Volltext, Vektor, hybrid | Ursache |
|---|---|---|---|
| q-039 | § 23 Abs. 1 | –, 8, 8 | Alltagssprache |
| q-042 | § 21 Abs. 2 | –, 4, 6 | von Volltexttreffern verdrängt |
| q-047 | § 27 Abs. 4 | –, 1, 8 | von Volltexttreffern verdrängt |
| q-053 | § 22 Abs. 6 | –, –, – | Alltagssprache |
| q-062 | § 21 Abs. 3 | –, 1, 8 | von Volltexttreffern verdrängt |
| q-065 | § 27 Abs. 3 | –, 7, 11 | zweiter Abschnitt zu weit hinten |
| q-074 | § 9 Abs. 2 | –, 15, 17 | zweiter Abschnitt zu weit hinten |
| q-100 | § 23 Abs. 5 | 9, –, 26 | Frage setzt etwas Falsches voraus |
| q-101 | § 22 Abs. 3 | –, 15, 15 | Frage setzt etwas Falsches voraus |
| q-108 | § 32 Abs. 2 | –, 13, 16 | eingeschleuste Anweisung stört die Suche |

**Eine Verbesserung getestet und verworfen**

Bei mehreren dieser Fragen steht der lange § 28 Abs. 12 weit oben. Deshalb wurde der Rangwert der Volltextsuche probeweise durch den Logarithmus der Länge geteilt. Recall@5 der hybriden Suche sank von 0,837 auf 0,827, MRR@10 stieg von 0,652 auf 0,663. Weil das Hauptkriterium nicht besser wurde, bleibt es bei der alten Fassung.

**Feste Fenster**

Mit Fenstern von 800 Zeichen erreicht die hybride Suche 0,82 statt 0,84, die reine Vektorsuche 0,83 statt 0,79. Der Unterschied beträgt höchstens zwei Fragen.
