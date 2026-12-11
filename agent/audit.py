"""Audit-Log (JSON Lines). Enthält keine Klardaten des Tickets: Kunde, Absender, E-Mail und alle maskierten
Werte werden vor dem Schreiben durch Platzhalter ersetzt; Ticketinhalte nur maskiert oder als Hash.
Passt zu ISO 27001: jede Entscheidung des Agenten ist nachvollziehbar."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

from .config import LOG_DIR

LOG_FILE = LOG_DIR / "audit.jsonl"


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# Jeder Eintrag sagt, wohin Daten gingen: Anbieter, Region, remote ja/nein, Ergebnis der Egress-Prüfung
# ("passed"/"blocked" bei Remote-Aufrufen, "n/a" bei Schritten ohne Versand).
KONTEXT_STANDARD = {"provider": "-", "region": "-", "remote": False, "egress_check": "n/a"}


def _schwaerzen(obj, regeln: list[tuple[re.Pattern, str]]):
    if isinstance(obj, str):
        for muster, ersatz in regeln:
            obj = muster.sub(ersatz, obj)
        return obj
    if isinstance(obj, dict):
        return {k: _schwaerzen(v, regeln) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_schwaerzen(v, regeln) for v in obj]
    return obj


def write(ticket_id: str, schritt: str, status: str, details: dict | None = None,
          kontext: dict | None = None, schwaerzen: dict[str, str] | None = None) -> dict:
    """schwaerzen: Originalwert -> Platzhalter. Jeder bekannte Klarwert des Tickets (Kunde, Absender,
    E-Mail, alle maskierten Werte) wird vor dem Schreiben ersetzt – auch in Modellausgaben."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    # Längste Werte zuerst ("Firma, Ort" vor "Firma"); nur ganze Wörter, damit "Max" nicht "maximal" trifft
    regeln = [(re.compile(rf"(?<!\w){re.escape(o.strip())}(?!\w)", re.IGNORECASE), ph)
              for o, ph in sorted((schwaerzen or {}).items(), key=lambda kv: -len(kv[0].strip()))
              if len(o.strip()) >= 2]
    details = _schwaerzen(details or {}, regeln)
    entry = {
        "zeit": datetime.now().isoformat(timespec="seconds"),
        "ticket": ticket_id,
        "schritt": schritt,
        "status": status,
        **{k: (kontext or {}).get(k, v) for k, v in KONTEXT_STANDARD.items()},
        "details": details or {},
    }
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_last(n: int = 50) -> list[dict]:
    if not LOG_FILE.exists():
        return []
    lines = LOG_FILE.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(line) for line in lines[-n:]][::-1]
