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

**Hybride Suche (24.12.2026, `dev`)**

- Recall@5 steigt von 0,56 auf 0,84, bei Fragen in Alltagssprache von 0,15 auf 0,69. Das Ziel von 0,80 gilt für den Testteil und ist damit noch nicht belegt.
- Zahlen, Fehleranalyse und eine verworfene Verbesserung: [Bericht](eval/2026-12-24_hybrid_dev.md). Modellwahl: [ADR-0005](adr/0005-embedding-model.md).

**Enthaltung vor dem Sprachmodell (25.12.2026, `dev`)**

- Die Suchsignale trennen beantwortbare und nicht beantwortbare Fragen schlecht. Mit den gewählten Schwellen enthält sich das System bei 2 von 14 nicht beantwortbaren Fragen und bei keiner beantwortbaren ([ADR-0008](adr/0008-abstention-thresholds.md)).
- Schwellen neu bestimmen: `fundstelle eval calibrate --split dev`.

**Antworten**

- `fundstelle eval run --with-answers --repeats 3` misst Kernaussagen, Belege, richtige Enthaltung und falsche Antworten. Bisher lief das nur mit Attrappen, es gibt also noch keine Zahlen zur Antwortqualität.
- `eval sample` zieht 40 Antworten für die Bewertung von Hand, `eval judge` lässt ein zweites Modell bewerten. Dessen Urteil zählt nur, wenn es genug mit der Bewertung von Hand übereinstimmt (Cohens Kappa mindestens 0,6).
- `eval report --format html` schreibt einen Bericht als einzelne Datei.

**Qualitätsschranke**

- `retrieval-gate` misst jeden Pull Request und vergleicht mit `eval/baseline.json`. Mehr als 0,02 darunter bedeutet Fehlschlag.
- Ein neuer Bezugswert braucht einen eigenen Commit `eval(baseline): …` mit Begründung ([ADR-0011](adr/0011-quality-gate.md)).

Einzelheiten zur Volltextsuche: [Bericht](eval/2026-12-24_lexical_dev.md), Läufe in `eval/runs/`. Gemessen wurde in der CI, der genannte Commit gehört zum Pull Request.
