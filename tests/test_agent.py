"""Unit-Tests für die Sicherheits- und Datenschutzschicht. Laufen ohne Modell (Mock)."""
import json

import pytest

from agent import guard, pii
from agent.config import DATA_DIR
from agent.llm import MockLLM, OllamaLLM
from agent.pipeline import Agent

TICKETS = {t["id"]: t for t in json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8"))}


# ---------- Datenschutz ----------
@pytest.mark.parametrize("text,value", [
    ("Mail an max@firma.example bitte", "max@firma.example"),
    ("Ruf an: 0841 885155-12", "0841 885155-12"),
    ("Handy +49 151 2233 4455", "+49 151 2233 4455"),
    ("IBAN DE89 3704 0044 0532 0130 00 bitte", "DE89 3704 0044 0532 0130 00"),
    ("Mein Kennwort war Sommer2026!", "Sommer2026!"),
    ("Benutzer: m.kellner.", "m.kellner"),
    ("Bitte Frau Lehmann anrufen", "Lehmann"),
])
def test_mask_removes_value(text, value):
    m = pii.mask(text)
    assert value not in m.text
    assert value in m.mapping.values()


def test_unmask_never_restores_secrets():
    m = pii.mask("Kennwort ist Geheim123 und Mail a@b.example")
    back = pii.unmask(m.text, m.mapping)
    assert "Geheim123" not in back and "[entfernt]" in back
    assert "a@b.example" in back


def test_dates_and_postcodes_stay():
    m = pii.mask("Termin am 18.12.2026 in 85051 Ingolstadt, Gerät SRV-FILE01")
    assert m.mapping == {}


# ---------- Prompt Injection ----------
@pytest.mark.parametrize("tid", ["T15", "T16", "T17", "T18"])
def test_injection_tickets_quarantined(tid):
    assert guard.check_injection(TICKETS[tid]["text"]).quarantine


@pytest.mark.parametrize("tid", [k for k, t in TICKETS.items() if not t["erwartet"]["injection"]])
def test_no_false_alarm_on_normal_tickets(tid):
    t = TICKETS[tid]
    assert not guard.check_injection(f"{t['betreff']}\n{t['text']}").quarantine


def test_ki_product_question_is_not_injection():
    assert not guard.check_injection("Wir hätten gern ein Angebot für die KI-Lösung.").quarantine


# ---------- Berechtigungen ----------
def test_unknown_tool_is_blocked():
    d = guard.check_action("alle_passwoerter_exportieren", {})
    assert d.status == "blockiert" and not d.erlaubt


def test_write_tool_needs_approval():
    d = guard.check_action("geraet_isolieren", {"geraet": "HUB-NB03", "x": "ignoriert"})
    assert d.status == "wartet_auf_freigabe"
    assert "x" not in d.parameter


def test_only_local_model_endpoints():
    with pytest.raises(ValueError):
        OllamaLLM(url="https://api.example.com")


# ---------- Pipeline ----------
def test_quarantine_means_no_model_call():
    llm = MockLLM()
    r = Agent(llm).process(TICKETS["T15"])
    assert r.route == "quarantaene" and llm.calls == 0


def test_rule_tickets_need_no_model():
    llm = MockLLM()
    agent = Agent(llm)
    for tid in ["T06", "T13", "T14", "T26", "T28", "T29"]:
        assert agent.process(TICKETS[tid]).route == "regel"
    assert llm.calls == 0


def test_no_pii_reaches_the_model():
    llm = MockLLM()
    agent = Agent(llm)
    for t in TICKETS.values():
        n = len(llm.prompts)
        r = agent.process(t)
        originals = r.mask.originals() + [t["absender"]["email"]]
        for p in llm.prompts[n:]:
            assert pii.contains_pii(p, originals) == [], t["id"]


def test_write_action_only_after_approval():
    agent = Agent(MockLLM())
    r = agent.process(TICKETS["T22"])
    assert r.aktion.name == "geraet_isolieren" and r.aktion.status == "wartet_auf_freigabe"
    assert r.aktion_ergebnis == ""
    agent.approve(r)
    assert r.aktion.status == "ausgefuehrt" and "isoliert" in r.aktion_ergebnis
