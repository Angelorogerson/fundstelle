**ADR-0002: Kein RAG-Framework**

Stand: 25.12.2026. Status: angenommen.

**Frage**

Baut Fundstelle auf einem Framework wie LangChain oder LlamaIndex auf?

**Entscheidung**

Nein. Zerlegung, Rangfusion, Enthaltung und Belegprüfung sind eigener Code. Bibliotheken übernehmen nur klar abgegrenzte Aufgaben: PDF lesen, Vektoren berechnen, HTTP, Datenbank. Erwogen wurden LangChain und LlamaIndex.

**Gründe**

- Ein Framework spart Zeit, versteckt aber genau die Teile, von denen die Zusage "mit Beleg oder gar nicht" abhängt.
- Diese Teile sollen einzeln getestet, gemessen und erklärt werden können.

**Folgen**

- Es entsteht etwas mehr eigener Code, der gepflegt werden muss.
- Jede Regel hat eine Stelle im Code und eigene Tests. Bei einer falschen Antwort lässt sich nachvollziehen, welcher Schritt sie verursacht hat.

**Kippt, wenn**

Kein Grund absehbar. Wird ein Framework doch gebraucht, kommt es als Adapter dazu und nicht als Umbau.
