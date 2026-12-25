**ADR-0014: Ports und Adapter in einem modularen Monolithen**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Wie wird der Code gegliedert, wenn ein Entwickler einen Dienst baut, aber Sprachmodell, Embeddings und Datenbank austauschbar sein sollen?

**Entscheidung**

Ein Paket mit diesen Teilen:

- `domain`: reine Fachlogik, nur Standardbibliothek
- `ports`: Schnittstellen
- `services`: Abläufe
- `adapters`: Datenbank, Embeddings, Sprachmodelle, PDF, Dateien
- `api`, `web`, `cli`, `eval`: Schalen, die ihre Adapter nur über `bootstrap` bekommen

Erwogen wurden Schichten ohne Schnittstellen und Microservices.

**Gründe**

- Der Kern lässt sich ohne Datenbank und ohne Modell testen.
- Die Betriebsarten des Sprachmodells unterscheiden sich nur im Adapter.
- Getrennte Dienste brächten Netzwerkfehler, Versionsabgleich und Betriebsaufwand, aber keinen Teil, der unabhängig wachsen muss.

**Folgen**

- Die Regeln stehen in `.importlinter` und lassen die CI bei einem Verstoß fehlschlagen.
- Der Aufbau ist etwas umfangreicher, als ein Prototyp ihn bräuchte.
- Der Vergleich mit festen Fenstern ([ADR-0004](0004-structural-chunking.md)) nutzt denselben Suchablauf, nur mit anderen Adaptern.
