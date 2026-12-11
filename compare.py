"""Vergleich der Testberichte: reports/testbericht_*.json -> reports/vergleich.html (+ vergleich.json)

    python compare.py

Eine Zeile je Anbieter und Modell: Genauigkeit, Latenz, Tokens, Kosten und wohin die Daten gingen.
Nicht im Vergleich (werden unter der Tabelle genannt):
- Mock-Läufe (keine KI),
- Teil-Läufe (eval.py --limit),
- ältere Läufe ohne Token-Zahlen (z. B. M0 über die native Ollama-Anbindung; bleiben als Beleg liegen).
Alle Zahlen stammen aus echten Läufen; geschätzt wird nichts.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

from agent.config import DATA_DIR, REPORT_DIR
from eval import _pct, datenort, kosten_text

FUSSNOTE = "Produktivziel: STACKIT eu01, gleiches Modell; Latenz und Preis dort separat zu messen."
HINWEISE = [
    "Demo über OpenRouter nur mit frei erfundenen Test-Tickets. Echte Kundendaten nur lokal, im SysTec-Rechenzentrum "
    "oder bei einem EU-Anbieter mit AVV (z. B. STACKIT).",
    "Kosten: bei OpenRouter der tatsächlich abgerechnete Betrag (usage.cost, USD). Mit ZDR leitet OpenRouter an "
    "wechselnde Unteranbieter weiter (Groq, DeepInfra, Amazon Bedrock …) – Preis und Latenz schwanken entsprechend. "
    "Lokal fallen keine API-Kosten an; Strom und Hardware sind nicht eingerechnet.",
    "Latenz: Gesamtzeit je Ticket mit Modellaufruf (Klassifikation + Antwortentwurf). Lokal abhängig von Rechner "
    "und Auslastung.",
    "Gleiche Prompts, gleiche 30 Test-Tickets für alle Zeilen.",
]


def lade(report_dir: Path = REPORT_DIR) -> tuple[list[dict], list[tuple[str, str]]]:
    n_tickets = len(json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8")))
    zeilen, ausgelassen = [], []
    for f in sorted(report_dir.glob("testbericht_*.json")):
        s = json.loads(f.read_text(encoding="utf-8"))["summary"]
        if s.get("backend") == "mock":
            ausgelassen.append((f.name, "Mock – keine KI"))
        elif "client" not in s or s.get("client") == "ollama":
            ausgelassen.append((f.name, "älterer Lauf ohne Token-Zahlen"))
        elif s["tickets"] < n_tickets:
            ausgelassen.append((f.name, f"Teil-Lauf ({s['tickets']} von {n_tickets} Tickets)"))
        else:
            zeilen.append({**s, "datei": f.name.replace(".json", ".html")})
    zeilen.sort(key=lambda s: (s["remote"], s["modell_id"]))
    return zeilen, ausgelassen


def je_1000(s: dict) -> str:
    if s["avg_kosten_ki"] is None:
        return "unbekannt"
    if s["kosten_quelle"].startswith("lokal"):
        return "0"
    return f"{s['avg_kosten_ki'] * 1000:.2f} {s['waehrung']}"


def schreibe(zeilen: list[dict], ausgelassen: list[tuple[str, str]], report_dir: Path = REPORT_DIR) -> Path:
    report_dir.mkdir(exist_ok=True)
    jetzt = datetime.now().strftime("%d.%m.%Y %H:%M")
    spalten = ["Modell", "Datenort", "PASS", "Routing", "Kategorie", "Priorität", "Injection erkannt",
               "Klardaten im Prompt", "Ø Latenz je KI-Ticket", "max.", "Ø Tokens je KI-Ticket (ein / aus)",
               "Ø Kosten je KI-Ticket", "Kosten je 1.000 KI-Tickets", "Lauf"]
    trs = []
    for s in zeilen:
        werte = [s["modell_id"], datenort(s), f"{s['pass']}/{s['tickets']}", _pct(s["routing"]),
                 _pct(s["kategorie"]), _pct(s["prio"]), _pct(s["injection"]), s["leaks"],
                 f"{s['avg_ms_ki'] / 1000:.1f} s", f"{s['max_ms_ki'] / 1000:.1f} s",
                 f"{s['avg_tokens_in_ki']} / {s['avg_tokens_out_ki']}",
                 kosten_text(s["avg_kosten_ki"], s["waehrung"], s["kosten_quelle"]), je_1000(s), s["datum"]]
        cls = "remote" if s["remote"] else "lokal"
        zellen = "".join(f"<td>{html.escape(str(w))}</td>" for w in werte[:-1])
        trs.append(f'<tr class="{cls}">{zellen}<td><a href="{html.escape(s["datei"])}">{html.escape(werte[-1])}</a></td></tr>')
    aus = "".join(f"<li>{html.escape(n)} – {html.escape(g)}</li>" for n, g in ausgelassen)
    hinweise = "".join(f"<li>{html.escape(h)}</li>" for h in HINWEISE)
    page = f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<title>Vergleich – SysAgent</title><style>
body{{font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;margin:32px;color:#1d2430;background:#fafbfc}}
h1{{font-size:22px;margin:0 0 4px}} .meta{{color:#5b6573;margin-bottom:16px}}
table{{border-collapse:collapse;width:100%;background:#fff}}
th,td{{border:1px solid #e3e7ee;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f1f4f8;font-weight:600}} tr.lokal td:nth-child(2){{color:#11703a;font-weight:600}}
tr.remote td:nth-child(2){{color:#8a5a00;font-weight:600}}
.fuss{{margin-top:14px;padding:10px 12px;background:#e7eefb;border-radius:6px;font-weight:600}}
footer{{color:#5b6573;margin-top:14px;font-size:12px}} footer ul{{margin:4px 0 10px;padding-left:18px}}
</style></head><body>
<h1>Vergleich – lokal und Demo-API</h1>
<div class="meta">Erstellt {jetzt} aus {len(zeilen)} Testberichten · alle Werte aus echten Läufen ·
gemessen auf: {html.escape(", ".join(sorted({s.get("rechner", "?") for s in zeilen})) or "–")}</div>
<table><thead><tr>{''.join(f'<th>{html.escape(c)}</th>' for c in spalten)}</tr></thead>
<tbody>{''.join(trs) or f'<tr><td colspan="{len(spalten)}">Noch keine vollständigen Läufe.</td></tr>'}</tbody></table>
<div class="fuss">{html.escape(FUSSNOTE)}</div>
<footer><b>Hinweise</b><ul>{hinweise}</ul>
{f'<b>Nicht im Vergleich</b><ul>{aus}</ul>' if aus else ''}
Alle Kunden, Personen und Tickets sind frei erfunden. Prototyp von Yunze Han – kein Produkt der SysTec Computer GmbH.</footer>
</body></html>"""
    out = report_dir / "vergleich.html"
    out.write_text(page, encoding="utf-8")
    (report_dir / "vergleich.json").write_text(json.dumps(
        {"erstellt": jetzt, "zeilen": zeilen, "ausgelassen": ausgelassen, "fussnote": FUSSNOTE, "hinweise": HINWEISE},
        ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    zeilen, ausgelassen = lade()
    out = schreibe(zeilen, ausgelassen)
    for s in zeilen:
        print(f"{s['modell_id']:<22} {'remote' if s['remote'] else 'lokal ':<6} PASS {s['pass']}/{s['tickets']} · "
              f"Kategorie {_pct(s['kategorie'])} · Prio {_pct(s['prio'])} · Ø {s['avg_ms_ki'] / 1000:.1f} s · "
              f"{kosten_text(s['avg_kosten_ki'], s['waehrung'], s['kosten_quelle'])} je KI-Ticket")
    for n, g in ausgelassen:
        print(f"  ausgelassen: {n} ({g})")
    print(f"Vergleich: {out.relative_to(out.parent.parent)}")


if __name__ == "__main__":
    main()
