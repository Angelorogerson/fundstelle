**ADR-0003: PostgreSQL mit pgvector statt eigener Vektordatenbank**

Stand: 24.12.2026. Status: angenommen.

**Frage**

Wo liegen Abschnitte, Volltextindex und Vektoren?

**Entscheidung**

Alles liegt in einer PostgreSQL-Datenbank mit pgvector. Qdrant, Chroma und FAISS wurden erwogen.

**Gründe**

- Deutsche Volltextsuche und Vektorsuche laufen auf denselben Zeilen. Wird ein Dokument neu eingelesen, verschwinden alte Vektoren in derselben Transaktion.
- Es gibt nur einen Dienst zu betreiben, und dafür kostenlose Angebote.
- Für 138 Abschnitte bringt eine eigene Vektordatenbank nichts.

**Messung**

Eine hybride Suche dauerte in der CI im 95. Perzentil 11 ms, einschließlich der Berechnung des Fragevektors.

**Kippt, wenn**

Der Bestand über etwa 100 000 Abschnitte wächst und die Suche zu langsam wird.
