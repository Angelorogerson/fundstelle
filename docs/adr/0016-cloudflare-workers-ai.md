**ADR-0016: Freie Fragen über Cloudflare Workers AI**

Stand: 25.12.2026. Status: angenommen am 24.12.2026 unter zwei Vorbehalten: Ein Modell besteht die Messung, und die offene Frage zum Ort der Verarbeitung (OP-7) ist geklärt.

**Frage**

Studierende stellen eigene Fragen, dafür reichen Aufzeichnungen nicht. Welches Sprachmodell antwortet im öffentlichen Betrieb, bei 0 Euro, Nutzern im EWR und Fragen, die Persönliches enthalten können?

**Entscheidung**

Cloudflare Workers AI über die OpenAI-kompatible Schnittstelle, als Ausweichmodus hinter `replay`. Das Modell wird nach Messung gewählt.

**Erwogen**

Angaben der Anbieter, abgerufen am 22.12.2026:

| Möglichkeit | Warum nicht |
|---|---|
| nur Aufzeichnungen | beantworten keine freien Fragen; bleiben als Notbetrieb |
| Gemini Free | verlangt für Anwendungen mit Nutzern im EWR den bezahlten Dienst |
| Groq Free | speichert Kundendaten in den USA; auf der geprüften Seite keine Aussage zum Training |
| Mistral | ein kostenloser Tarif war auf den geprüften Seiten nicht belegt |
| eigener Server | nicht für 0 Euro |

**Gründe**

Erneut geprüft am 25.12.2026:

- 10.000 Neurons pro Tag sind kostenlos. Danach schlagen Aufrufe im Free-Tarif fehl, statt Geld zu kosten ([Preise](https://developers.cloudflare.com/workers-ai/platform/pricing/)).
- Laut Anbieter werden Inhalte nicht zum Training genutzt und bei gewöhnlichen Anfragen nach der Antwort nicht aufbewahrt ([Datennutzung](https://developers.cloudflare.com/workers-ai/platform/data-usage/)).

**Offen: Ort der Verarbeitung (OP-7)**

- Die Seite zur Datennutzung nennt keinen Ort.
- Laut [Übersicht zur Datenlokalisierung](https://developers.cloudflare.com/data-localization/compatibility/) lässt sich Workers AI nicht mit "Regional Services" verwenden. Eine Beschränkung auf die EU ist auf diesem Weg also nicht möglich.
- Bleibt die Frage offen, startet der Dienst ohne freie Fragen.

**Kandidaten**

Laut Katalog am 25.12.2026 verfügbar, geschätzt mit 2.700 Eingabe- und 512 Ausgabe-Token je Antwort:

| Modell | Neurons je Antwort | Antworten am Tag |
|---|---|---|
| `@cf/ibm-granite/granite-4.0-h-micro` | 9 | 1.100 |
| `@cf/zai-org/glm-4.7-flash` | 34 | 290 |
| `@cf/google/gemma-4-26b-a4b-it` | 39 | 260 |
| `@cf/openai/gpt-oss-20b` | 63 | 160 |

- Das eigene Limit von 150 Aufrufen am Tag passt zu allen vier.
- Zwei frühere Kandidaten, `llama-3.1-8b-instruct-fp8-fast` und `qwen3-30b-a3b-fp8`, stehen nicht mehr im Katalog. Modelle verschwinden also innerhalb von Monaten; ein Wechsel muss ohne Codeänderung gehen.

**Messung**

Noch keine. Festzuhalten sind je Kandidat Falschantwortquote, Anteil gültiger Ausgaben, Neurons je Antwort und Antwortzeit.

**Folgen**

- Es entsteht eine Abhängigkeit von einem Anbieter. Adapter, eigenes Tageslimit und Notbetrieb begrenzen sie. Lokal läuft Fundstelle weiter ohne externe Dienste.
- Vor der ersten Frage steht auf der Seite, dass freie Fragen an Cloudflare gehen.
- Der JSON-Modus des Anbieters garantiert kein Schema. Prüfung und zweiter Versuch bleiben nötig.

**Kippt, wenn**

Kein Modell die Mindestwerte erreicht (höchstens 10 Prozent falsche Antworten auf nicht beantwortbare Fragen, keine Aussage mit ungültiger Fundstelle), OP-7 negativ ausgeht oder der Tarif entfällt.
