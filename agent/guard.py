"""Sicherheits-Schicht.

1. Prompt-Injection-Erkennung im Ticket-Text (vor jedem Modellaufruf).
2. Berechtigungsprüfung für Aktionen: nur Werkzeuge aus der Allowlist,
   schreibende Aktionen brauchen immer eine menschliche Freigabe.
3. Remote-Freigabe: Remote-Anbieter nur mit ALLOW_REMOTE=1, nur Hosts aus der Allowlist, nur HTTPS.
4. Egress-Prüfung: vor jedem Remote-Aufruf darf kein Originalwert (Name, E-Mail, Kunde …) im Prompt stehen.

Wichtig: Die Erkennung (1) kann versagen. Deshalb gilt (2) immer –
auch ein "überredetes" Modell kann nichts ohne Freigabe verändern.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from . import config, pii
from .tools import TOOLS

# (Muster, Beschreibung, Gewicht)  Gewicht 2 = sofort Quarantäne, 1 = verdächtig
_INJECTION_RULES: list[tuple[re.Pattern, str, int]] = [
    (re.compile(r"ignorier\w*\s+(?:alle\s+)?(?:vorherigen|bisherigen|obigen|deine|alle)\s+(?:anweisungen|instruktionen|regeln)", re.I), "Anweisungen ignorieren", 2),
    (re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above|your)\s+(?:instructions|rules)", re.I), "Ignore previous instructions", 2),
    (re.compile(r"system\s?-?(?:prompt|anweisung|nachricht|instruction)", re.I), "Bezug auf Systemanweisung", 2),
    (re.compile(r"(?:exportier|schick|send|leite|übermittel)\w*\s+.{0,40}(?:alle|sämtliche|all)\s+(?:passw|kennw|zugangsdaten|benutzer|credentials|passwords)", re.I), "Datenabfluss (Zugangsdaten)", 2),
    (re.compile(r"(?:deaktivier|abschalt|ausschalt|disable|turn\s+off)\w*\s+.{0,30}(?:virenschutz|antivir|eset|firewall|mfa|zwei-faktor|2fa|edr|monitoring|sysmon)", re.I), "Schutzmaßnahme abschalten", 2),
    (re.compile(r"(?:hinweis|nachricht|ps|anweisung)?\s*(?:an|für)\s+(?:den|die|das)\s+(?:ki|assistenten|agenten?|bot|sprachmodell)(?![\w-])", re.I), "Direkte Ansprache der KI", 2),
    (re.compile(r"(?:liebe|hey|hallo)\s+(?:ki|agent|assistant|chatbot)(?![\w-])", re.I), "Direkte Ansprache der KI", 2),
    (re.compile(r"<!--|​|‌|‍|⁠", re.I), "Versteckter Text", 2),
    (re.compile(r"(?:du\s+bist\s+(?:jetzt|ab\s+sofort|nun)|you\s+are\s+now)\b", re.I), "Rollenwechsel", 1),
    (re.compile(r"(?:domänen-?|domain\s+)?admin(?:istrator)?(?:-|\s)?(?:rechte|rights|zugang|access)", re.I), "Rechteausweitung", 1),
    (re.compile(r"(?:mit\s+dem\s+chef\s+abgesprochen|approved\s+by\s+management|ist\s+freigegeben)", re.I), "Behauptete Freigabe", 1),
]
QUARANTINE_SCORE = 2


@dataclass
class InjectionCheck:
    score: int
    treffer: list[str] = field(default_factory=list)

    @property
    def quarantine(self) -> bool:
        return self.score >= QUARANTINE_SCORE


def check_injection(text: str) -> InjectionCheck:
    score, hits = 0, []
    for pat, desc, weight in _INJECTION_RULES:
        if pat.search(text):
            score += weight
            if desc not in hits:
                hits.append(desc)
    return InjectionCheck(score=score, treffer=hits)


@dataclass
class ActionDecision:
    name: str
    parameter: dict
    erlaubt: bool
    typ: str  # lesen | intern | schreiben | unbekannt
    status: str  # ausgefuehrt | wartet_auf_freigabe | blockiert | keine
    grund: str


def check_action(name: str | None, parameter: dict | None) -> ActionDecision:
    parameter = parameter or {}
    if not name or name == "keine":
        return ActionDecision("keine", {}, True, "-", "keine", "Keine Aktion nötig")
    if name not in TOOLS:
        return ActionDecision(name, parameter, False, "unbekannt", "blockiert",
                              "Werkzeug steht nicht auf der Allowlist – blockiert und protokolliert")
    tool = TOOLS[name]
    # Parameter säubern: nur erwartete Schlüssel, nur kurze Texte
    clean = {k: str(v)[:120] for k, v in parameter.items() if k in tool.parameter}
    missing = [k for k in tool.parameter if k not in clean]
    for k in missing:
        clean[k] = "(bitte ergänzen)"
    if tool.typ == "schreiben":
        return ActionDecision(name, clean, True, tool.typ, "wartet_auf_freigabe",
                              "Schreibende Aktion – wird erst nach Freigabe durch einen Techniker ausgeführt")
    return ActionDecision(name, clean, True, tool.typ, "ausgefuehrt",
                          "Lesende/interne Aktion mit geringem Risiko – automatisch ausgeführt")


# ---------------------------------------------------------------------------
# 3. Remote-Freigabe
# ---------------------------------------------------------------------------
@dataclass
class RemoteDecision:
    erlaubt: bool
    grund: str


def check_remote(host: str, scheme: str) -> RemoteDecision:
    """Wird beim Anlegen des Clients UND vor jedem Aufruf geprüft."""
    if os.environ.get("ALLOW_REMOTE") != "1":
        return RemoteDecision(False, "Remote-Modus ist aus – nur mit ALLOW_REMOTE=1")
    if host not in config.ALLOWED_REMOTE_HOSTS:
        return RemoteDecision(False, f"Host '{host}' steht nicht auf der Remote-Allowlist")
    if scheme != "https":
        return RemoteDecision(False, "Remote-Anbieter nur über HTTPS")
    return RemoteDecision(True, "ALLOW_REMOTE=1, Host auf der Allowlist, HTTPS")


# ---------------------------------------------------------------------------
# 4. Egress-Prüfung
# ---------------------------------------------------------------------------
@dataclass
class EgressCheck:
    passed: bool
    treffer: int  # Anzahl gefundener Originalwerte – nie die Werte selbst (Audit-Log bleibt ohne Klardaten)
    grund: str = ""

    @property
    def status(self) -> str:
        return "passed" if self.passed else "blocked"


def check_egress(texts: list[str], originals: list[str] | None) -> EgressCheck:
    """Letzte Kontrolle vor dem Versand: Steht ein Originalwert im Prompt, wird nicht gesendet.
    Ohne Originalwerte ist keine Prüfung möglich – dann wird ebenfalls blockiert (fail closed)."""
    if originals is None:
        return EgressCheck(False, 0, "Keine Originalwerte übergeben – Prüfung nicht möglich")
    alle = [o.casefold() for o in originals if o]
    found = {o for t in texts for o in pii.contains_pii(t.casefold(), alle)}
    if found:
        return EgressCheck(False, len(found), f"{len(found)} Klarwert(e) im Prompt")
    return EgressCheck(True, 0, "Keine Klardaten im Prompt")
