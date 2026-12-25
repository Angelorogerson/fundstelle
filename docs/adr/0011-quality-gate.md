**ADR-0011: Qualitätsschranke auf dem Entwicklungsteil, Testteil nur bei Veröffentlichungen**

Stand: 24.12.2026. Status: angenommen.

**Frage**

Woran erkennt die CI, dass eine Änderung die Suche verschlechtert?

**Entscheidung**

- Jeder Pull Request misst die hybride Suche auf dem Entwicklungsteil und vergleicht sie mit `eval/baseline.json`. Liegt Recall@5 oder MRR@10 mehr als die Toleranz darunter, schlägt der Job fehl.
- Der Testteil wird nur bei Veröffentlichungen gemessen. Wer ihn bei jeder Änderung ansieht, optimiert unbemerkt auf ihn.
- Passen Goldstandard oder Modell nicht zum Bezugswert, ist das ein Fehler und kein Bestehen.
- Der Bezugswert ändert sich nur in einem eigenen Commit mit Begründung.

**Nachweis, dass die Schranke greift (24.12.2026)**

Die Suche wurde in einem Wegwerf-Branch absichtlich verschlechtert. Beide Jobs schlugen fehl. Bezugswert: Recall@5 0,837, MRR@10 0,652.

| Änderung | Recall@5 | MRR@10 |
|---|---|---|
| Höchstlänge der Abschnitte halbiert | 0,779, verletzt | 0,637, gehalten |
| Vektorsuche ohne Gewicht | 0,577, verletzt | 0,462, verletzt |

**Folgen**

- Eine Frage entspricht bei 52 Fragen 0,019 Recall@5.
- Der Bezugswert ist vorläufig, solange der Goldstandard nicht von einem Menschen bestätigt ist.
