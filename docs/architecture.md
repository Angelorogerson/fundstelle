**Architektur**

Modularer Monolith mit Ports und Adaptern. Die Schichtregeln stehen in `.importlinter` und werden in der CI geprüft; `domain` nutzt nur die Standardbibliothek.

**Einlesen einer Ordnung**

```mermaid
flowchart LR
    PDF[PDF] --> R[PypdfReader<br/>Text je Seite]
    R --> C[cleaning<br/>Kopfzeilen, Trennungen,<br/>Inhaltsverzeichnis]
    C --> S[structure<br/>Paragrafen, Absätze,<br/>Anlagen]
    S --> K[chunking<br/>Abschnitte mit<br/>stabiler Kennung]
    K --> B[ingest_report<br/>Prüfbericht]
    B -->|ohne Fehler| D[(PostgreSQL)]
    B -->|mit Fehler| X[nichts gespeichert]
```

**Suche**

```mermaid
flowchart LR
    Q[Frage] --> L[Volltext<br/>20 Treffer]
    Q --> E[Fragevektor<br/>ONNX] --> V[Vektorsuche<br/>20 Treffer]
    L --> F[Rangfusion]
    V --> F
    F --> T[Trefferliste]
```

Nennt die Frage einen Paragrafen, stehen dessen Abschnitte immer vorn. `fundstelle index` berechnet fehlende Vektoren; fehlen welche, bricht die Suche mit einem Hinweis ab.

**Regeln, die nicht offensichtlich sind**

- Ein Abschnitt ist ein Absatz oder ein Paragraf ohne Absätze. Seine Kennung ist `rpo-2026:§23.1`; Teile überlanger Absätze enden auf `~1`, `~2`.
- Ein Inhaltsverzeichnis ohne Seitenzahlen endet dort, wo sein erster Paragraf zum zweiten Mal vorkommt.
- Zwischentitel wie "Abschnitt II - Prüfungsorgane" gehören zu keinem Paragrafen und werden entfernt.
- Eine Zeile wie "§ 28 Absatz 7." ist ein umbrochener Verweis und kein neuer Paragraf.
- Verweise auf Paragrafen, die es im Dokument nicht gibt, gehören zu einem anderen Gesetz und werden nicht gespeichert.
- Unter einer Kennung wird nur eine Datei akzeptiert. Eine neue Fassung bekommt eine neue Kennung.

**Bekannte Grenzen**

- Anlagen werden übersprungen, bei der RPO 2026 die Notentabelle.
- Tabellen innerhalb eines Absatzes werden zu Fließtext, zum Beispiel in § 22 Abs. 1.
- Geschützte und gescannte PDFs werden abgelehnt.
- Bei Aufzählungen wie "§ 15 Absatz 2, 3 und 4" wird nur der erste Verweis erkannt.
