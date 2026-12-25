**ADR-0005: multilingual-e5-small als Embedding-Modell**

Stand: 24.12.2026. Status: angenommen, vorläufig bis zur Bestätigung des Goldstandards.

**Regel, vor der Messung festgelegt**

Gewählt wird das kleinste Modell, dessen Recall@5 in der hybriden Suche höchstens 0,02 unter dem besten liegt.

**Messung**

Alle Modelle laufen als int8-Fassung mit ONNX Runtime, gemessen auf 52 Fragen des Entwicklungsteils. Das Volltextgewicht beträgt 0,5.

| Modell | Datei | Recall@5 hybrid | MRR@10 hybrid | Recall@5 nur Vektor | mit 512 MB und 0,1 CPU |
|---|---|---|---|---|---|
| multilingual-e5-small | 118 MB | 0,837 | 0,652 | 0,788 | Spitze 370 MB, 0,10 s je Frage |
| multilingual-e5-base | 278 MB | 0,837 | 0,669 | 0,846 | abgebrochen, zu wenig Speicher |
| bge-m3 | 569 MB | 0,779 | 0,700 | 0,837 | abgebrochen, zu wenig Speicher |

**Entscheidung**

`intfloat/multilingual-e5-small`. Es erfüllt die Regel und ist als einziges mit dem kostenlosen Hosting vereinbar.

**Nachtrag vom 25.12.2026: Datei der Urheber**

Die gemessene ONNX-Datei stammte von einem Dritten (Xenova), der keine Lizenz nennt. Das Image gibt sie aber weiter. Die Urheber des Modells bieten selbst eine 8-Bit-Fassung an, unter der Lizenz des Modells (MIT). Gemessen auf vier Rechnern der CI:

| Datei | Recall@5 hybrid | Recall@10 hybrid | MRR@10 hybrid | Recall@5 nur Vektor |
|---|---|---|---|---|
| bisher, Xenova | 0,837 | 0,904 | 0,652 | 0,788 |
| Urheber, Prozessor mit AVX512-VNNI (drei Rechner, gleiche Werte) | 0,837 | 0,914 | 0,655 | 0,837 |
| Urheber, Prozessor ohne AVX512-VNNI (ein Rechner) | 0,837 | 0,914 | 0,684 | 0,856 |

- Seitdem nutzt Fundstelle die Datei der Urheber. Die Schwellen der Enthaltung (ADR-0008) wurden damit neu bestimmt und bleiben gleich.
- Die Datei ist für AVX512-VNNI gedacht. Ohne diese Befehle weichen die Vektoren etwas ab, schlechter wurde die Suche dabei nicht. Trotzdem sollten Abschnitte und Fragen möglichst auf ähnlichen Prozessoren berechnet werden.

**Nachtrag vom 25.12.2026: ein Thread**

Zeit je Frage in einem Container-ähnlichen Rahmen mit 512 MB und 0,1 CPU, acht Rechner der CI, je zwei Läufe mit 20 Fragen:

| Prozessor | Voreinstellung, Median | Voreinstellung, langsamste | ein Thread, Median | ein Thread, langsamste |
|---|---|---|---|---|
| AMD EPYC 7763 (drei Rechner) | 0,6 bis 3,0 s | 5,3 s | 0,1 s | 0,2 s |
| AMD EPYC 9V74 (zwei Rechner) | 0,3 bis 0,4 s | 1,3 s | unter 0,1 s | 0,1 s |
| Intel Xeon 8573C, AMD EPYC 9V45 (drei Rechner) | 0,1 s | 0,2 s | höchstens 0,1 s | 0,1 s |

- Werte der Datei der Urheber. Die Datei von Xenova verhält sich genauso, ihre langsamste Frage dauerte 5,8 s.
- Grund: Mehrere Threads warten in einer Schleife aufeinander und verbrauchen so das knappe Zeitguthaben. Fundstelle rechnet deshalb mit einem Thread.

**Was dabei auffiel**

- Die Datei `tokenizer.json` belegt geladen etwa 350 MB und sprengte die Grenze. Das ursprüngliche SentencePiece-Vokabular braucht etwa 70 MB. In 504 Vergleichstexten, darunter alle Abschnitte und Goldfragen, wich nur die Behandlung von Leerraum am Rand und von ausgeschriebenen Sonderzeichen wie `<s>` ab. Leerraum am Rand wird jetzt vorher entfernt. Sonderzeichen in einer Frage gelten als gewöhnlicher Text.
- int8-Modelle rechnen nicht auf jedem Prozessor gleich. In acht Läufen mit e5-small blieb Recall@5 der hybriden Suche gleich, MRR@10 schwankte um 0,004. Bei e5-base schwankte Recall@5 der Vektorsuche zwischen 0,788 und 0,846.

**Grenzen**

- Die 370 MB gelten für Suche ohne Webserver und Datenbankverbindung. Der ganze Dienst wird vor der Veröffentlichung gemessen.
- Modell und Gewicht wurden auf denselben 52 Fragen gewählt. Auf neuen Fragen ist mit etwas schlechteren Werten zu rechnen.

**Folgen**

Nach einem Modellwechsel sind Vektoren, Bezugswert und die Schwellen der Enthaltung neu zu bestimmen.
