"""Regeln zuerst, KI nur wo nötig.

Standardfälle laufen ohne Modellaufruf: schneller, billiger, vorhersagbar.
("Dafür brauchen wir eigentlich gar keine KI.")
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SIGNATUR = "Viele Grüße\nIhr SysTec-Support-Team"


@dataclass
class RuleHit:
    regel: str
    kategorie: str
    prioritaet: str
    aktion: str
    parameter: dict
    antwort: str | None
    beschreibung: str


_AUTO = re.compile(r"^\s*(?:automatische antwort|abwesenheitsnotiz|out of office)|ich bin bis .{0,25} nicht im büro", re.I | re.M)
_RECHNUNG = re.compile(r"\[IBAN_\d+\]|lastschrift|abbuch|rechnungsadresse|bankverbindung", re.I)
_BESTELLUNG = re.compile(r"\btoner\b|\bangebot\s+für\b|\bbestellen\b|\bnachbestellen\b", re.I)
_PASSWORT = re.compile(
    r"(?:passwort|kennwort)\s+(?:vergessen|zurücksetzen|abgelaufen)|(?:konto|account)\s+(?:ist\s+)?gesperrt", re.I
)


def match_rules(text: str, sender_ph: str) -> RuleHit | None:
    anrede = f"Guten Tag {sender_ph},"

    if _AUTO.search(text):
        return RuleHit("Abwesenheitsnotiz", "Automatische Antwort", "P3", "keine", {}, None,
                       "Automatische Antwort erkannt – Ticket wird ohne Bearbeitung geschlossen")

    if _RECHNUNG.search(text):
        return RuleHit("Rechnung/Bankdaten", "Verwaltung/Rechnung", "P3", "an_buchhaltung_weiterleiten",
                       {"grund": "Änderung Bankverbindung/Rechnung laut Ticket"},
                       f"{anrede}\n\nvielen Dank für Ihre Nachricht. Wir haben Ihr Anliegen an unsere Buchhaltung "
                       f"weitergegeben; sie meldet sich bei Ihnen.\n\n{SIGNATUR}",
                       "Bankdaten im Ticket – an Buchhaltung, Bankdaten gehen nie an ein Modell")

    if _BESTELLUNG.search(text):
        return RuleHit("Bestellung/Angebot", "Bestellung/Angebot", "P3", "an_inside_sales_weiterleiten",
                       {"grund": "Bestellung bzw. Angebotsanfrage laut Ticket"},
                       f"{anrede}\n\nvielen Dank für Ihre Anfrage. Unser Inside-Sales-Team kümmert sich darum und "
                       f"meldet sich mit einem Angebot bzw. einer Bestätigung.\n\n{SIGNATUR}",
                       "Bestellung/Angebot – direkt an Inside Sales")

    if _PASSWORT.search(text):
        user = re.search(r"\[BENUTZER_\d+\]", text)
        hinweis = ""
        if "[GEHEIMNIS_" in text:
            hinweis = ("\n\nWichtig: Ihre Nachricht enthielt ein Passwort. Wir haben es aus dem Ticket entfernt. "
                       "Bitte verwenden Sie dieses Passwort nicht mehr und senden Sie Passwörter nie per E-Mail.")
        return RuleHit("Passwort/Konto gesperrt", "Konto/M365", "P2", "passwort_reset_link_senden",
                       {"benutzer": user.group(0) if user else sender_ph},
                       f"{anrede}\n\nwir haben Ihre Anfrage erhalten. Nach Prüfung durch einen Techniker erhalten Sie "
                       f"einen Link zum Zurücksetzen an Ihre hinterlegte E-Mail-Adresse.{hinweis}\n\n{SIGNATUR}",
                       "Standardfall Passwort – fester Ablauf, kein KI-Aufruf")
    return None
