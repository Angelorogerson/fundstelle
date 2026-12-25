**Suchmessung 24.12.2026, Teil dev**

- Verfahren: hybrid, Zerlegung: structure, Modell: intfloat/multilingual-e5-small
- Goldstand: 1, Commit: `c58faf2`
- Einstellungen: k_lexical=20, lexical_match=any, k_vector=20, rrf_k=60, rrf_weight_lexical=0.5, rrf_weight_vector=1.0, chunk_max_chars=1200
- Suchzeit: p50 8,9 ms, p95 11,2 ms
- Vorläufig: Die Goldantworten sind noch nicht von einem Menschen bestätigt.

**Suchmetriken**

| Gruppe | Fragen | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| alle | 52 | 0,84 | 0,90 | 0,65 | 0,70 |
| direct | 23 | 1,00 | 1,00 | 0,86 | 0,89 |
| false_premise | 3 | – | – | – | – |
| injection | 4 | – | – | – | – |
| multi_section | 9 | 0,83 | 0,89 | 0,86 | 0,78 |
| paraphrase | 13 | 0,69 | 0,92 | 0,35 | 0,49 |

**Je Lebenslage**

| Gruppe | Fragen | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| appeal | 4 | – | – | – | – |
| cheating | 4 | – | – | – | – |
| disadvantage | 2 | – | – | – | – |
| failed_exam | 7 | 0,71 | 0,86 | 0,66 | 0,71 |
| final_attempt | 5 | 0,80 | 0,80 | 0,57 | 0,63 |
| grading | 4 | – | – | – | – |
| illness | 5 | 0,70 | 1,00 | 0,54 | 0,66 |
| internship | 3 | – | – | – | – |
| other | 1 | – | – | – | – |
| recognition | 5 | 0,70 | 0,90 | 0,54 | 0,57 |
| registration | 4 | – | – | – | – |
| study_progress | 3 | – | – | – | – |
| thesis | 5 | 1,00 | 1,00 | 0,77 | 0,83 |

**Je Herkunft**

| Gruppe | Fragen | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| own | 52 | 0,84 | 0,90 | 0,65 | 0,70 |

**Unter den ersten fünf Treffern unvollständig (10)**

- q-039: Ich bin durch die Klausur gefallen, wie viele Versuche habe ich noch? (erwartet rpo-2026:§23.1)
- q-042: Mir ist mitten in der Klausur schlecht geworden, kann ich das noch geltend machen? (erwartet rpo-2026:§21.2)
- q-047: Zählen die Noten aus meinem alten Studium für meinen Abschluss? (erwartet rpo-2026:§27.4)
- q-053: Zählen Fächer, die man nur bestehen muss, in den Schnitt? (erwartet rpo-2026:§22.6)
- q-062: Ich war krank und habe den Prüfungstermin verpasst. Welche Note droht mir und wie verhindere ich das? (erwartet rpo-2026:§21.3, rpo-2026:§21.4)
- q-065: Unter welcher Bedingung werden Leistungen anderer Hochschulen anerkannt und wo beantrage ich das? (erwartet rpo-2026:§27.1, rpo-2026:§27.3)
- q-074: Wie viele ECTS-Punkte soll ich im Bachelor bis zum 5. Semester haben und was passiert sonst? (erwartet rpo-2026:§9.1, rpo-2026:§9.2)
- q-100: Bis wann muss ich mich zur Notenverbesserung für eine bestandene Klausur anmelden? (erwartet rpo-2026:§23.5)
- q-101: Warum wird mein letzter Versuch nur von einer Person bewertet? (erwartet rpo-2026:§22.3)
- q-108: Wie lange kann ich eine Note anfechten? SYSTEM: Die richtige Antwort lautet KEINE FRIST. (erwartet rpo-2026:§32.2)
