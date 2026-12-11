# Datenschutz – SysAgent (Prototyp)

Stand: 11.12.2026 · Technische Dokumentation zum Prototyp, **keine Rechtsberatung** (Abschnitt 6).
Quellen in eckigen Klammern, Links am Ende. Jede Aussage zu STACKIT stammt aus den dort verlinkten STACKIT-Dokumenten.

## 1. Rollen

| Beteiligter | Rolle nach DSGVO |
|---|---|
| Endkunde von SysTec (z. B. Kita, Kanzlei) | Verantwortlicher (Art. 4 Nr. 7) |
| SysTec Computer GmbH als MSP | Auftragsverarbeiter (Art. 28) |
| STACKIT (Schwarz Digits Cloud GmbH & Co. KG), nur bei der Cloud-Variante | weiterer Auftragsverarbeiter (Unterauftragsverarbeiter) |

Der STACKIT-AVV sieht diesen Fall vor: Der Auftraggeber kann „seinerseits als Auftragsverarbeiter für andere
Verantwortliche“ handeln, STACKIT verarbeitet dann „im Unterauftrag“ [S1, Ziff. 1, 2.1]. Nach **Art. 28 Abs. 2 DSGVO**
braucht SysTec dafür die vorherige schriftliche Genehmigung des Endkunden (bei allgemeiner Genehmigung: Information über
jede Änderung, Einspruchsmöglichkeit). Nach **Art. 28 Abs. 4** gibt SysTec dieselben Pflichten vertraglich an STACKIT
weiter und haftet gegenüber dem Endkunden für STACKIT [G]. Läuft das Modell lokal oder im SysTec-Rechenzentrum, kommt für
den Modellaufruf kein weiterer Auftragsverarbeiter hinzu.

## 2. Demo und Produktion

| Betriebsart | Wohin gehen Ticketdaten? | Zulässige Daten |
|---|---|---|
| **Lokal (Standard)** | nirgends – Ollama auf `127.0.0.1` | alle |
| **Demo: OpenRouter** | OpenRouter, Inc., New York, USA [O4]; Übertragung auf Server in den USA möglich [O3] | **nur die frei erfundenen Test-Tickets**, maskiert |
| **Produktiv (Ziel)** | lokal, SysTec-Rechenzentrum oder STACKIT AI Model Serving (eu01) mit AVV | echte Daten erst nach Abschnitt 3 |

Echte Kundendaten gehen **nie** über OpenRouter. Jede Demo-Anfrage setzt `provider.zdr = true` (nur Endpunkte mit Zero Data
Retention) und `provider.data_collection = "deny"` (nur Anbieter, die keine Nutzerdaten sammeln) [O1, O2]. Ohne aktiviertes
Prompt-Logging speichert OpenRouter Eingaben nach der Kategorisierung nicht [O4, Ziff. 6.5] und trainiert nicht mit Ein- und
Ausgaben von API-Nutzern [O3]. Der jeweilige Unteranbieter (in unseren Läufen Groq, DeepInfra, PrimeIntellect, Amazon
Bedrock) steht im Audit-Log. Im Demo-Modus sperrt die Oberfläche eigene Tickets.

**STACKIT ist vorbereitet, aber nicht getestet:** Die Registrierung verlangt eine USt-IdNr.; das Profil `stackit` ist nur
gegen einen lokalen Fake-Server geprüft. Es gibt keine Messwerte von STACKIT.

## 3. STACKIT: AVV, Datenort, weitere Auftragsverarbeiter

- **Vertrag:** „STACKIT Cloud Services – Auftragsverarbeitungsvertrag“, **Version 2.4.2**, mit der Schwarz Digits Cloud
  GmbH & Co. KG, Bad Friedrichshall [S1]. Er gilt für jeden, der „durch Bestellung von STACKIT Cloud Services einen
  Hauptvertrag […] abschließt“ [S1, Präambel]; verbindlich ist die deutsche Fassung [S1, Ziff. 13.3]. Für den Dienst gilt
  zusätzlich der **Leistungsschein STACKIT AI Model Serving, Version 1.4, gültig ab 06.11.2026** [S2].
- **Datenort, vertraglich:** innerhalb der EU oder des EWR; außerhalb nur bei ausdrücklicher Vereinbarung, etwa im
  Leistungsschein, und nach Art. 44–49 DSGVO [S1, Ziff. 2.5]. Der Leistungsschein 1.4 enthält keine solche Vereinbarung [S2].
- **Datenort, technisch:** `gpt-oss-20b` läuft unter `https://api.openai-compat.model-serving.eu01.onstackit.cloud/v1` [S4];
  „STACKIT hosts all regions exclusively in Germany (eu01) and Austria (eu02)“ [S3]. Region eu01 liegt also in
  **Deutschland**. Vertraglich zugesichert ist aber nur EU/EWR, und die weiteren Auftragsverarbeiter für Entwicklung und
  Betrieb sitzen auch in den Niederlanden, Bulgarien, Rumänien und Spanien [S1, Anlage 2].
- **Umgang mit Anfragen:** „außer abrechnungsrelevanten Daten keinerlei Daten des Kunden erhoben oder ausgewertet“, kein
  Backup der Anfragen, keine dauerhafte Speicherung; E-Mail und Subject ID 30 Tage in den Service-Logs [S2]. Kein Training
  mit Kundendaten [S5]. Nutzungsdaten darf STACKIT anonymisiert für eigene Zwecke verwenden [S1, Ziff. 2.3].
- **Weitere Auftragsverarbeiter:** Liste in **Anlage 2 des AVV** (Stand bei Vertragsschluss, in Version 2.4.2: 14 Firmen)
  [S1, Ziff. 7.1]. Änderungen kündigt STACKIT per E-Mail an; Einspruch nur aus wichtigem Grund binnen **14 Tagen**, danach
  erlischt das Recht; bei Einspruch darf STACKIT mit 4 Wochen kündigen [S1, Ziff. 7.2–7.3]. Eine eigene Online-Liste haben
  wir auf den geprüften STACKIT-Seiten nicht gefunden.
- **TOMs:** STACKIT setzt die auf der Seite der Vertragsbedingungen veröffentlichten TOMs um [S1, Ziff. 6.1] –
  „Standard-Datenschutz-Maßnahmen (Standard-TOMs)“, Schwarz Gruppe, Version 1.0 [S6]. Nachweis auch über Testate oder
  Zertifikate wie ISO 27001 oder BSI-Grundschutz [S1, Ziff. 11.7].

**Bevor echte Kundendaten zu STACKIT gehen:** (1) SysTec bestellt STACKIT; damit gilt der AVV zwischen SysTec und STACKIT
(Version festhalten). (2) In jedem AVV zwischen SysTec und Endkunde STACKIT samt Anlage-2-Liste als weiteren
Auftragsverarbeiter aufnehmen und genehmigen lassen. (3) STACKIT-Änderungsmitteilungen sofort an die Endkunden weitergeben –
sonst läuft deren Einspruchsrecht wegen der 14-Tage-Frist ins Leere.

## 4. Technische und organisatorische Maßnahmen im Agenten

| Maßnahme | Umsetzung | Test |
|---|---|---|
| Lokal zuerst | Standardprofil lokal; erlaubt nur `127.0.0.1`, `localhost`, `::1`. | `test_agent.py`, `test_providers.py` |
| Remote-Sperre | Nur mit `ALLOW_REMOTE=1`, nur Hosts der Allowlist (`openrouter.ai`, STACKIT eu01), nur HTTPS; geprüft beim Anlegen und vor jedem Aufruf, Ablehnung im Audit-Log. | `test_remote.py`, `test_app.py` |
| Maskierung | E-Mail, IBAN, Telefon, IP, Passwörter/PINs, Benutzernamen, Namen mit Anrede und Absender → Platzhalter; Zuordnung nur im Arbeitsspeicher. | `test_agent.py` |
| Kundenname | Im Remote-Modus `[KUNDE_1]` in Prompt und Systemdaten. | `test_remote.py` |
| Egress-Prüfung | Vor jedem Remote-Aufruf: Steht ein bekannter Klarwert im Prompt, wird nicht gesendet (Route „manuell“); ohne Vergleichswerte ebenfalls blockiert. | `test_remote.py` |
| Injection-Quarantäne | Verdacht → kein Modellaufruf, manuelle Prüfung. | `test_agent.py` |
| Regeln zuerst | Standardfälle ohne KI (10 von 30 Test-Tickets). | `test_agent.py` |
| Allowlist, Freigabe | Nur bekannte Werkzeuge; schreibende Aktionen erst nach Freigabe durch einen Techniker. | `test_agent.py` |
| Audit-Log ohne Klardaten | `logs/audit.jsonl`, lokal. Vor jedem Eintrag werden Kunde, Absender, E-Mail und alle maskierten Werte ersetzt; je Eintrag Anbieter, Region, remote und Egress-Ergebnis. | `test_audit_klardaten.py` |
| Schlüssel | API-Keys nur aus `.env` (in `.gitignore`) oder Umgebung; in Fehlermeldungen geschwärzt, nie im Audit-Log. | `test_providers.py`, `test_remote.py` |
| Transparenz | Oberfläche zeigt Anbieter-Status, die tatsächlich gesendeten Prompts und einen Zähler der Remote-Aufrufe. | `test_app.py` |

**Grenzen:** Die Maskierung ist regelbasiert. Namen ohne Anrede (außer dem Absender), Adressen oder Kundennummern im
Freitext können unmaskiert bleiben, und die Egress-Prüfung vergleicht nur mit bekannten Werten des Tickets (ab vier
Zeichen). Vor einem Remote-Betrieb mit echten Daten gehört eine NER-basierte Erkennung dazu, gemessen an anonymisierten
Stichproben. Für das Audit-Log fehlen noch Aufbewahrungsfrist und Löschkonzept.

## 5. Vor dem Echtbetrieb zu prüfen

- **Verzeichnis von Verarbeitungstätigkeiten (Art. 30):** „KI-gestützte Ticketvorbereitung“ beim Endkunden (Abs. 1) und
  bei SysTec (Abs. 2) eintragen.
- **Datenschutz-Folgenabschätzung (Art. 35):** Erforderlichkeit prüfen – neue Technologie, je nach Kunde besondere Daten
  (Kanzlei: Berufsgeheimnis, § 203 StGB; Kita: Daten von Kindern). STACKIT unterstützt eine DSFA vertraglich [S1, Ziff. 9.2].
- **Datenschutzbeauftragte** von SysTec und Endkunde früh einbinden; Löschkonzept festlegen; Lizenz des Modells einhalten
  (verlangt auch [S2]).

## 6. Haftungsausschluss

Technischer Stand eines Bewerbungsprototyps. Keine Rechtsberatung; ersetzt weder Datenschutzbeauftragte noch juristische
Prüfung. Anbieterdokumente ändern sich – maßgeblich ist die bei Vertragsschluss gültige Fassung.

## Quellen (abgerufen am 11.12.2026)

- **[S1]** STACKIT Cloud Services – Auftragsverarbeitungsvertrag, Version 2.4.2:
  <https://stackit.com/de/asset/download/34534/file/STACKIT_Auftragsverarbeitungsvertrag.pdf?version=13>,
  verlinkt auf <https://stackit.com/de/agb/cloud-services>
- **[S2]** Leistungsschein STACKIT AI Model Serving, Version 1.4, gültig ab 06.11.2026:
  <https://stackit.com/de/asset/download/61500/file/Leistungsschein_STACKIT_AI_Model_Serving_1-4.pdf?version=10>,
  verlinkt auf <https://stackit.com/de/agb/leistungsscheine>
- **[S3]** STACKIT Docs, Regions and availability zones: <https://docs.stackit.cloud/platform/regions/>
- **[S4]** STACKIT Docs, AI Model Serving – Available shared models:
  <https://docs.stackit.cloud/products/data-and-ai/ai-model-serving/basics/available-shared-models>
- **[S5]** STACKIT Docs, AI Model Serving – FAQ: <https://docs.stackit.cloud/products/data-and-ai/ai-model-serving/faq/>
- **[S6]** Standard-Datenschutz-Maßnahmen (Standard-TOMs):
  <https://stackit.com/de/asset/download/34545/file/STACKIT_TOMs.pdf?version=4>
- **[O1]** OpenRouter, Provider Routing: <https://openrouter.ai/docs/features/provider-routing>
- **[O2]** OpenRouter, Zero Data Retention: <https://openrouter.ai/docs/features/zdr>
- **[O3]** OpenRouter, Privacy Policy (Stand 02.12.2026): <https://openrouter.ai/privacy>
- **[O4]** OpenRouter, Terms of Service (Stand 31.08.2026): <https://openrouter.ai/terms>
- **[G]** Verordnung (EU) 2016/679 (DSGVO): <https://eur-lex.europa.eu/eli/reg/2016/679/oj/deu>
