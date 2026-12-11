"""Datenschutz-Schicht: personenbezogene Daten werden ersetzt, bevor ein Modell
den Text sieht. Die Zuordnung Platzhalter -> Original bleibt nur lokal im Speicher.

Auch wenn das Modell lokal läuft, ist das sinnvoll (Defense in Depth):
- Prompts und Logs enthalten keine Klardaten.
- Später kann man das Modell austauschen, ohne das Datenschutzkonzept neu zu bauen.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Reihenfolge ist wichtig: IBAN vor Telefon, sonst werden IBAN-Ziffern als Telefonnummer erkannt.
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[0-9A-Z]{4}){4}(?:\s?[0-9A-Z]{1,4})?\b")),
    ("TEL", re.compile(r"(?<![\w.\[])(?:\+49|0049|0)\s?[1-9][\d\s/\-()]{5,}\d")),
    ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
]

# Passwörter/PINs, die Kunden (leider) in Tickets schreiben
_SECRET = re.compile(
    r"((?:passwort|kennwort|password|pin)\s*(?:ist|lautet|war|:|=)\s*)(\S+)", re.IGNORECASE
)
# Benutzernamen
_USER = re.compile(r"((?:benutzer(?:name)?|user(?:name)?|login)\s*[:=]\s*)([\w.\-]*\w)", re.IGNORECASE)
# "Herr Müller", "Frau Dr. Lehmann"
_NAME_TITLE = re.compile(
    r"\b(Herrn?|Frau|Hr\.|Fr\.)\s+((?:Dr\.\s+)?[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?)"
)


@dataclass
class MaskResult:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)  # Platzhalter -> Original

    @property
    def entities(self) -> list[tuple[str, str]]:
        """(Platzhalter, Typ) – ohne Originalwerte, darf angezeigt/geloggt werden."""
        return [(ph, ph.strip("[]").rsplit("_", 1)[0]) for ph in self.mapping]

    def originals(self) -> list[str]:
        return list(self.mapping.values())


class _Masker:
    def __init__(self) -> None:
        self.mapping: dict[str, str] = {}
        self._reverse: dict[tuple[str, str], str] = {}
        self._counter: dict[str, int] = {}

    def placeholder(self, typ: str, value: str) -> str:
        key = (typ, value.strip())
        if key not in self._reverse:
            self._counter[typ] = self._counter.get(typ, 0) + 1
            ph = f"[{typ}_{self._counter[typ]}]"
            self._reverse[key] = ph
            self.mapping[ph] = value.strip()
        return self._reverse[key]


def mask(text: str, known_names: list[str] | None = None, masker: _Masker | None = None) -> MaskResult:
    m = masker or _Masker()
    out = text

    # 1) Geheimnisse zuerst (sie könnten sonst teilweise als etwas anderes erkannt werden)
    out = _SECRET.sub(lambda g: g.group(1) + m.placeholder("GEHEIMNIS", g.group(2)), out)
    out = _USER.sub(lambda g: g.group(1) + m.placeholder("BENUTZER", g.group(2)), out)

    # 2) Bekannte Namen (Absender aus den Ticket-Metadaten): voller Name, dann Vorname
    for full in sorted(known_names or [], key=len, reverse=True):
        full = full.strip()
        if not full:
            continue
        ph = m.placeholder("NAME", full)
        out = re.sub(re.escape(full), ph, out)
        first = full.split()[0]
        if len(first) > 2 and first not in {"Dr.", "Prof."}:
            out = re.sub(rf"\b{re.escape(first)}\b", ph, out)

    # 3) Muster
    for typ, pat in _PATTERNS:
        out = pat.sub(lambda g, typ=typ: m.placeholder(typ, g.group(0)), out)

    # 4) Anreden mit Nachnamen
    out = _NAME_TITLE.sub(lambda g: g.group(1) + " " + m.placeholder("NAME", g.group(2)), out)

    return MaskResult(text=out, mapping=dict(m.mapping))


def mask_customer(text: str, kunde: str, masker: _Masker) -> tuple[str, str]:
    """Nur für Remote-Anbieter: Kundenname (Firma, ohne Ort) -> [KUNDE_n].
    Die Kundenliste eines MSP ist Geschäftsgeheimnis. Gibt (Text, Platzhalter) zurück;
    der Platzhalter steht in der Zuordnung des Maskers und wird lokal zurückübersetzt."""
    firma = kunde.split(",")[0].strip()
    if len(firma) < 3:
        return text, kunde
    ph = masker.placeholder("KUNDE", firma)
    for variante in (kunde.strip(), firma):  # erst mit Ort ("Firma GmbH, Ort"), dann nur die Firma
        text = re.sub(re.escape(variante), ph, text, flags=re.IGNORECASE)
    return text, ph


def unmask(text: str, mapping: dict[str, str]) -> str:
    """Platzhalter lokal zurückübersetzen. Geheimnisse werden NIE zurückgeschrieben."""
    for ph, original in sorted(mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        replacement = "[entfernt]" if ph.startswith("[GEHEIMNIS_") else original
        text = text.replace(ph, replacement)
    return text


def contains_pii(text: str, originals: list[str]) -> list[str]:
    """Für Tests: welche Originalwerte tauchen (noch) im Text auf?"""
    return [o for o in originals if o and len(o) > 3 and o in text]
