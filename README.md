# SysAgent – lokaler Ticket-Agent (Prototyp für die SysTec Computer GmbH)

Prototyp von **Yunze Han** im Rahmen der Bewerbung „KI-Macher / AI Engineer“.
Kein Produkt der SysTec Computer GmbH. Alle Kunden, Personen und Tickets sind frei erfunden;
die Anbindungen an SysMon, SysPatch, SysBackUp und ESET/MDR sind **simuliert**.

> Auf die Frage aus der Stellenanzeige – „Welche Aufgabe würdest du zuerst automatisieren?“ –
> ist das meine Antwort: die Vorsortierung im Support-Postfach. Lokal, nachvollziehbar, mit Freigabe.

## Was der Agent macht

```
Ticket ─► Datenschutz ─► Sicherheitsprüfung ─► Regeln ─────────────► Antwort/Aktion
          (Platzhalter)   (Prompt Injection)    │ Standardfall, ohne KI
                               │                └► lokales Modell ─► Wissensbasis ─► Systemabfragen
                               └► Quarantäne                         (BM25)          (simuliert)
                                                                  ─► Antwortentwurf ─► Aktion
                                                                                       ├ lesen/intern: automatisch
                                                                                       └ schreiben: nur nach Freigabe
                                        alles ─► Audit-Log (ohne Klardaten)
```

| Baustein | Warum |
|---|---|
| Lokales Modell (Ollama) | Daten verlassen den Rechner nicht. Später: GPU-Server im SysTec-Rechenzentrum in Bayern. |
| Maskierung vor dem Modell | Namen, Telefon, E-Mail, IBAN, Benutzer, Passwörter → Platzhalter. Passwörter werden nie zurückgeschrieben. |
| Regeln zuerst | Passwort, Bestellung, Bankdaten, Abwesenheitsnotiz: schneller, billiger, vorhersagbar – ohne KI. |
| Prompt-Injection-Prüfung | Manipulierte Tickets landen in Quarantäne, ohne Modellaufruf. |
| Allowlist + Freigabe | Selbst ein „überredetes“ Modell kann nichts verändern: schreibende Aktionen nur nach Klick eines Technikers. |
| Testbericht | 30 Test-Tickets mit Sollwerten – wie ein Testlauf am HiL-Prüfstand. |
| Audit-Log | Jede Entscheidung nachvollziehbar (ISO 27001). |

## Starten

```bash
# 1. Ollama installieren: https://ollama.com  – dann Modell laden (einmalig, braucht Internet)
ollama pull qwen2.5:7b

# 2. Python-Pakete
pip install -r requirements.txt

# 3. Oberfläche
streamlit run app.py

# Testbericht mit dem echten Modell (reports/testbericht.html)
python eval.py

# Unit-Tests (laufen ohne Modell)
pytest -q
```

Anderes Modell: `AGENT_MODEL=qwen2.5:3b streamlit run app.py` (schneller) oder z. B. `llama3.1:8b`.
Ohne Modell (nur zum Testen der Oberfläche): `AGENT_PROVIDER=mock streamlit run app.py` – wird deutlich als MOCK markiert.

### Modell-Anbieter (`providers.toml`)

Ein Client für alle OpenAI-kompatiblen Endpunkte – gewechselt werden nur `base_url`, `model` und der
Name der Key-Variable. Standard ist `local` (Ollama unter `http://127.0.0.1:11434/v1`).

| Profil | Zweck | Status |
|---|---|---|
| `local` | Ollama auf diesem Rechner | Standard |
| `openrouter` | Demo mit `openai/gpt-oss-20b`, nur frei erfundene Test-Tickets | nur mit `ALLOW_REMOTE=1` |
| `stackit` | Produktivziel STACKIT eu01, gleiches Modell | vorbereitet, Zugang ausstehend |
| `mock`, `ollama` | Attrappe für Tests bzw. alte native Ollama-Anbindung | – |

API-Keys stehen nur in `.env` (Vorlage: `.env.example`, `.env` ist in `.gitignore`).
Testbericht für ein Profil: `python eval.py --provider local --model qwen2.5:3b`.

**Remote nur mit Sicherheitsnetz** (`agent/guard.py`):

1. Freigabe: nur mit `ALLOW_REMOTE=1`, nur Hosts aus der Allowlist (`openrouter.ai`, STACKIT eu01), nur HTTPS –
   geprüft beim Start und vor jedem Aufruf. Abgelehnte Versuche stehen im Audit-Log.
2. Kundenname: im Remote-Modus wird auch die Firma durch `[KUNDE_1]` ersetzt und erst lokal zurückübersetzt.
3. Egress-Prüfung: Steht vor dem Versand noch ein Originalwert (Name, E-Mail, Kunde …) im Prompt, wird nichts
   gesendet; das Ticket geht an einen Techniker (Route `manuell`).
4. Audit-Log: jeder Eintrag nennt `provider`, `region`, `remote` und `egress_check` (`passed`/`blocked`/`n/a`).

```bash
ALLOW_REMOTE=1 python eval.py --provider openrouter --limit 3   # Demo, nur erfundene Test-Tickets
ALLOW_REMOTE=1 streamlit run app.py                             # Oberfläche mit Demo-Anbieter
```

In der Oberfläche (ausgelegt ab 1024 × 640 Pixel, die Seitenleiste lässt sich einklappen): Anbieter-Auswahl in der Seitenleiste mit Status (grün „Lokal – nichts verlässt den Rechner“,
gelb „Demo: OpenRouter – nur synthetische, maskierte Daten“, grau „Produktiv: STACKIT eu01 / SysTec-RZ –
Zugang ausstehend“). Im Demo-Modus nur die erfundenen Test-Tickets (kein eigenes Ticket), je Ticket Zeit, Tokens
und Kosten sowie „An den Anbieter gesendet“ mit den tatsächlich gesendeten, maskierten Prompts.

### Vergleich lokal / Demo-API

```bash
python eval.py --provider local --model qwen2.5:3b
python eval.py --provider local --model qwen2.5:7b
ALLOW_REMOTE=1 python eval.py --provider openrouter
python compare.py        # -> reports/vergleich.html
```

Eine Zeile je Modell: Genauigkeit, Ø Latenz, Ø Tokens, Ø Kosten je Ticket und wohin die Daten gingen.
Mock-Läufe, Teil-Läufe (`--limit`) und ältere Läufe ohne Token-Zahlen werden nicht verglichen.

## Datenschutz

Rollen (Endkunde, SysTec, STACKIT), Unterschied Demo/Produktion, AVV mit STACKIT, technische und organisatorische
Maßnahmen des Agenten und offene Prüfpunkte: **[docs/DATENSCHUTZ.md](docs/DATENSCHUTZ.md)** – mit Quellen.
Kurz: Echte Kundendaten nur lokal, im SysTec-Rechenzentrum oder bei einem EU-Anbieter mit AVV (z. B. STACKIT eu01),
nie über OpenRouter.

## Offline-Demo

1. `ollama pull …` und `pip install …` vorher erledigen, App einmal starten.
   Ollama mit `OLLAMA_KEEP_ALIVE=30m ollama serve` starten, damit das Modell im Speicher bleibt
   (sonst wird es nach 5 Minuten entladen; Neuladen gemessen: 2,8 s für 3b, 4,8 s für 7b).
   Andere Programme schließen, besonders Videokonferenz und Bildschirmaufnahme – sie teilen sich die GPU.
2. WLAN ausschalten, „Status aktualisieren“ klicken. Die Seitenleiste zeigt „Internet: getrennt · alles läuft lokal“.
3. Ticket verarbeiten – der Agent arbeitet weiter.

## Struktur

```
agent/pii.py       Maskierung personenbezogener Daten
agent/guard.py     Prompt-Injection-Erkennung, Allowlist, Freigabe-Logik, Remote-Freigabe, Egress-Prüfung
agent/rules.py     Standardfälle ohne KI
agent/llm.py       OpenAI-kompatibler Client, alte Ollama-Anbindung, Mock für Tests
agent/providers.py Provider-Profile aus providers.toml
agent/kb.py        Wissensbasis mit BM25-Suche
agent/tools.py     Werkzeuge (simuliert)
agent/pipeline.py  Ablauf eines Tickets
agent/audit.py     Audit-Log (bekannte Klarwerte werden vor dem Schreiben ersetzt)
data/              30 Test-Tickets, Wissensbasis
eval.py            Testbericht (je Anbieter und Modell)
compare.py         Vergleichstabelle aller Testberichte
app.py             Oberfläche (Streamlit)
docs/DATENSCHUTZ.md  Datenschutz und AVV
```

## Nächste Schritte in einem echten Projekt

- Anbindung an das echte PSA/RMM-System (Tickets lesen, Entwürfe als interne Notiz zurückschreiben)
- Wissensbasis aus gelösten Tickets und der vorhandenen Dokumentation aufbauen
- Testset aus echten (anonymisierten) Tickets, Messung vor/nach Einführung
- Betrieb auf einem GPU-Server im eigenen Rechenzentrum, als Managed Service zum Monatspreis
