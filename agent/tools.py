"""Werkzeuge des Agenten – alle SIMULIERT.

Die Namen orientieren sich an den Managed Services der SysTec (SysMon, SysPatch,
SysBackUp, MDR). Es gibt keine echte Anbindung; die Antworten sind Beispielwerte.
In einem echten Projekt würden hier die APIs von RMM/PSA, Backup und EDR angebunden.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Callable


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


@dataclass(frozen=True)
class Tool:
    name: str
    typ: str  # lesen | intern | schreiben
    parameter: tuple[str, ...]
    beschreibung: str
    run: Callable[..., str]


def _sysmon(geraet: str = "", **_) -> str:
    s = _seed(geraet)
    cpu, ram = 20 + s % 70, 35 + s % 60
    state = "online" if s % 5 else "OFFLINE seit 07:41"
    return f"SysMon (simuliert): {geraet or 'Gerät'} {state}, CPU {cpu} %, RAM {ram} %, letzte Warnung vor {1 + s % 9} h"


def _syspatch(geraet: str = "", **_) -> str:
    s = _seed("patch", geraet)
    return (f"SysPatch (simuliert): {geraet or 'Gerät'} – {s % 6} Updates ausstehend, "
            f"Neustart {'erforderlich' if s % 2 else 'nicht erforderlich'}, Festplatte {50 + s % 45} % belegt")


def _sysbackup_status(kunde: str = "", **_) -> str:
    s = _seed("bkp", kunde)
    if s % 4 == 0:
        return f"SysBackUp (simuliert): {kunde} – letzter Job FEHLGESCHLAGEN (Ziel-Speicher 97 % voll), vorherige Sicherung gestern 02:00 OK"
    return f"SysBackUp (simuliert): {kunde} – letzte erfolgreiche Sicherung heute 02:00, Aufbewahrung 30 Tage"


def _mdr_status(geraet: str = "", **_) -> str:
    return (f"ESET/MDR (simuliert): {geraet or 'Gerät'} – 1 Erkennung in den letzten 24 h, "
            "Datei in Quarantäne verschoben, keine laterale Bewegung erkannt")


def _kunde(kunde: str = "", **_) -> str:
    return f"Kundenakte (simuliert): {kunde} – Managed-Services-Vertrag, SLA Reaktionszeit P1 1 h / P2 4 h / P3 1 Werktag"


def _done(text: str) -> Callable[..., str]:
    return lambda **kw: text.format(**{k: v for k, v in kw.items()})


TOOLS: dict[str, Tool] = {t.name: t for t in [
    # lesend – automatisch erlaubt
    Tool("sysmon_status", "lesen", ("geraet",), "Monitoring-Status eines Geräts abfragen", _sysmon),
    Tool("syspatch_status", "lesen", ("geraet",), "Patch-Stand eines Geräts abfragen", _syspatch),
    Tool("sysbackup_status", "lesen", ("kunde",), "Letzte Datensicherung des Kunden abfragen", _sysbackup_status),
    Tool("mdr_status", "lesen", ("geraet",), "Sicherheitsereignisse (ESET/MDR) abfragen", _mdr_status),
    Tool("kunde_nachschlagen", "lesen", ("kunde",), "Vertrag und SLA nachschlagen", _kunde),
    # intern – geringes Risiko, automatisch
    Tool("ticket_eskalieren", "intern", ("an", "grund"), "An 2nd-Level, Bereitschaft oder MDR-Team eskalieren",
         _done("Eskaliert an {an} (simuliert). Grund: {grund}")),
    Tool("an_inside_sales_weiterleiten", "intern", ("grund",), "Bestellung/Angebot an Inside Sales weitergeben",
         _done("An Inside Sales weitergeleitet (simuliert): {grund}")),
    Tool("an_buchhaltung_weiterleiten", "intern", ("grund",), "Rechnungs-/Bankthemen an die Buchhaltung geben",
         _done("An Buchhaltung weitergeleitet (simuliert): {grund}")),
    # schreibend – nur nach Freigabe
    Tool("passwort_reset_link_senden", "schreiben", ("benutzer",), "Reset-Link an hinterlegte Adresse senden",
         _done("Reset-Link für {benutzer} versendet (simuliert)")),
    Tool("sysbackup_wiederherstellen", "schreiben", ("pfad", "zeitpunkt"), "Datei/Ordner aus SysBackUp wiederherstellen",
         _done("Wiederherstellung von {pfad} (Stand {zeitpunkt}) gestartet (simuliert)")),
    Tool("druckerwarteschlange_leeren", "schreiben", ("drucker",), "Druckwarteschlange leeren, Spooler neu starten",
         _done("Warteschlange von {drucker} geleert, Spooler neu gestartet (simuliert)")),
    Tool("geraet_isolieren", "schreiben", ("geraet",), "Gerät per EDR vom Netzwerk isolieren",
         _done("{geraet} per EDR isoliert (simuliert)")),
]}

READ_TOOLS_BY_CATEGORY: dict[str, list[str]] = {
    "Arbeitsplatz/Hardware": ["sysmon_status", "syspatch_status"],
    "Server/Dienste": ["sysmon_status"],
    "Backup/Daten": ["sysbackup_status"],
    "Sicherheit": ["mdr_status"],
}


def tool_catalog_text() -> str:
    lines = []
    for t in TOOLS.values():
        if t.typ == "lesen":
            continue  # lesende Abfragen macht die Pipeline selbst
        lines.append(f"- {t.name}({', '.join(t.parameter)}): {t.beschreibung} [{t.typ}]")
    return "\n".join(lines)
