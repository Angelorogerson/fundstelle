**Messung**

**Goldstandard**

- `data/gold/gold.yaml` enthält 110 Fragen zur RPO vom 14.07.2026. Sie entstanden beim Lesen der Ordnung, bevor es die Suche gab.
- Stand: Entwurf. Erst wenn ein Mensch eine Antwort am Originaltext bestätigt hat, wird `reviewed: true` gesetzt. Bis dahin sind alle Zahlen vorläufig.
- Alle Fragen sind selbst geschrieben (`source: own`). Geplant sind mindestens 30 echte Fragen von Studierenden.
- `fundstelle gold check` prüft unter anderem, ob jeder Abschnitt existiert und ob jede Kernaussage im erwarteten Abschnitt steht.

**Regeln**

- 66 Fragen (`dev`) dienen der Entwicklung. 44 Fragen (`test`) werden nur zu Veröffentlichungen gemessen. Berichte über `test` nennen keine einzelnen Fragen.
- Die Zuordnung zu `dev` und `test` wird nie geändert.
- Suchmetriken beziehen sich auf die beantwortbaren Fragen, bei `dev` sind das 52.
- Gruppen mit weniger als fünf Fragen werden ohne Kennzahl gezeigt.

**Erste Messung der Volltextsuche (24.12.2026, `dev`)**

| Variante | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| ein Wort der Frage genügt, Abschnitte nach Paragraf und Absatz | 0,56 | 0,69 | 0,45 | 0,49 |
| alle Wörter der Frage nötig | 0,02 | 0,02 | 0,02 | 0,02 |
| ein Wort genügt, feste Fenster von 800 Zeichen | 0,55 | 0,68 | 0,43 | 0,46 |

- Fragen in ganzen Sätzen enthalten fast immer ein Wort, das in der Ordnung nicht vorkommt. Deshalb genügt jetzt ein gemeinsames Wort (`FUNDSTELLE_LEXICAL_MATCH=any`).
- Fragen nah am Wortlaut erreichen Recall@5 von 0,83, Fragen in Alltagssprache nur 0,15. Der Abstand ist der Grund für die geplante Vektorsuche.
- Die Zerlegung nach Paragraf und Absatz findet nicht messbar besser als feste Fenster. Warum sie trotzdem gewählt ist, steht in [ADR-0004](adr/0004-structural-chunking.md).

Einzelheiten: [Bericht](eval/2026-12-24_lexical_dev.md), Läufe in `eval/runs/`. Gemessen wurde in der CI, der genannte Commit gehört zum Pull Request.
