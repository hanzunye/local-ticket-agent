# CLAUDE.md – Regeln für dieses Repo

- Arbeitsplan: PLAN.md. Meilensteine der Reihe nach, keine Abkürzungen.
- Sprache: Code-Kommentare, UI-Texte, README und Testbericht auf Deutsch. Bezeichner dürfen deutsch oder englisch sein, aber einheitlich pro Datei.
- Nach jeder Änderung `pytest -q`. Ein Meilenstein ist erst fertig, wenn alle Tests grün sind.
- Sicherheitsschichten nie abschwächen: Maskierung (agent/pii.py), Injection-Prüfung, Allowlist und Freigabe (agent/guard.py), Regeln (agent/rules.py), Audit-Log. Neue Funktionen kommen zusätzlich dazu, nicht stattdessen.
- Lokaler Betrieb ist der Standard. Remote-Anbieter nur mit `ALLOW_REMOTE=1`, nur Hosts aus der Allowlist, nur nach bestandener Egress-Prüfung.
- Keine Geheimnisse im Code, in Logs, im Audit-Log oder in Tests. API-Keys nur aus Umgebungsvariablen (.env, in .gitignore).
- Nur die frei erfundenen Test-Tickets aus data/tickets.json verwenden. Keine echten Kundendaten.
- Der Mock-Modus bleibt erhalten und bleibt in der Oberfläche deutlich als MOCK markiert.
- Zahlen im Testbericht und auf der Website nur aus echten Läufen übernehmen, nie schätzen.
