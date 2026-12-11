"""M2: Remote nur mit Freigabe, Egress-Prüfung, Kundenname maskiert, kein API-Key in Logs.

Remote-Profile behalten ihre echte base_url (openrouter.ai, STACKIT); fake.http_client() leitet die
Anfragen auf einen lokalen Fake-Server um. Kein Test geht ins Netz.
"""
import json
import logging

import pytest

from agent import audit, pii, providers
from agent.config import DATA_DIR
from agent.llm import EgressBlocked, MockLLM, OpenAICompatLLM, RemoteBlocked, make_llm
from agent.pipeline import Agent
from agent.providers import Profile
from fake_openai import FakeOpenAI

TICKETS = {t["id"]: t for t in json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8"))}
FAKE_KEY = "sk-or-v1-TESTKEY-0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture
def fake():
    with FakeOpenAI(models=("fake-model", "openai/gpt-oss-20b")) as f:
        yield f


@pytest.fixture
def remote_an(monkeypatch):
    monkeypatch.setenv("ALLOW_REMOTE", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("STACKIT_API_KEY", FAKE_KEY)


def remote_llm(name: str, fake: FakeOpenAI) -> OpenAICompatLLM:
    return OpenAICompatLLM(providers.get(name), http_client=fake.http_client())


def audit_eintraege() -> list[dict]:
    if not audit.LOG_FILE.exists():
        return []
    return [json.loads(line) for line in audit.LOG_FILE.read_text(encoding="utf-8").splitlines()]


# ---------- 1. Ohne ALLOW_REMOTE kein Remote-Aufruf ----------
@pytest.mark.parametrize("wert", [None, "0", "true", "yes"])
def test_remote_refused_without_allow_remote(monkeypatch, fake, wert):
    if wert is not None:
        monkeypatch.setenv("ALLOW_REMOTE", wert)  # nur genau "1" schaltet frei
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("STACKIT_API_KEY", FAKE_KEY)
    for name in ("openrouter", "stackit"):
        with pytest.raises(RemoteBlocked, match="ALLOW_REMOTE"):
            remote_llm(name, fake)
    assert fake.requests == []
    e = [x for x in audit_eintraege() if x["schritt"] == "Remote-Freigabe"]
    assert [x["provider"] for x in e] == ["openrouter", "stackit"]
    assert all(x["status"] == "blockiert" and x["remote"] is True for x in e)


def test_remote_permission_is_checked_before_every_call(remote_an, monkeypatch, fake):
    llm = remote_llm("openrouter", fake)
    monkeypatch.delenv("ALLOW_REMOTE")
    r = Agent(llm).process(TICKETS["T22"])
    assert "ALLOW_REMOTE" in r.fehler and fake.chat_bodies() == []


# ---------- 2. Host nicht auf der Allowlist ----------
@pytest.mark.parametrize("url,grund", [
    ("https://api.example.com/v1", "Allowlist"),
    ("https://openrouter.ai.evil.example/api/v1", "Allowlist"),
    ("http://openrouter.ai/api/v1", "HTTPS"),
])
def test_remote_refused_for_host_not_on_allowlist(remote_an, fake, url, grund):
    p = Profile(name="fremd", base_url=url, model="m", api_key_env="OPENROUTER_API_KEY", remote=True, region="?")
    with pytest.raises(RemoteBlocked, match=grund):
        OpenAICompatLLM(p, http_client=fake.http_client())
    assert fake.requests == []
    assert audit_eintraege()[-1]["schritt"] == "Remote-Freigabe" and audit_eintraege()[-1]["status"] == "blockiert"


# ---------- 3. Egress-Prüfung ----------
def test_egress_blocks_raw_email_in_prompt(remote_an, fake):
    llm = remote_llm("openrouter", fake)
    mail = TICKETS["T25"]["absender"]["email"]
    with pytest.raises(EgressBlocked):
        llm.chat_text("System", f"Bitte antworten an {mail.upper()}", originals=[mail])  # auch in Großbuchstaben
    with pytest.raises(EgressBlocked):  # ohne Originalwerte keine Prüfung möglich -> fail closed
        llm.chat_text("System", "harmlos", originals=None)
    assert fake.chat_bodies() == [] and llm.calls == 0


def test_egress_stops_ticket_if_masking_fails(remote_an, fake, monkeypatch):
    """Simulierter Fehler in der Maskierung: die E-Mail bleibt im Text. Die Egress-Prüfung fängt es ab."""
    echtes_mask = pii.mask

    def kaputtes_mask(text, known_names=None, masker=None):
        r = echtes_mask(text, known_names, masker)
        for ph, original in r.mapping.items():
            if ph.startswith("[EMAIL_"):
                r.text = r.text.replace(ph, original)
        return r

    monkeypatch.setattr(pii, "mask", kaputtes_mask)
    t = TICKETS["T25"]  # enthält l.seidl@ib-seidl.example im Text
    r = Agent(remote_llm("openrouter", fake)).process(t)
    assert r.route == "manuell" and r.antwort_entwurf == "" and r.aktion.name == "keine"
    assert fake.chat_bodies() == []  # nichts gesendet
    e = [x for x in audit_eintraege() if x["ticket"] == "T25"]
    assert any(x["schritt"] == "Egress-Prüfung" and x["egress_check"] == "blocked" for x in e)
    assert e[-1]["schritt"] == "Abschluss" and e[-1]["status"] == "manuell"
    assert t["absender"]["email"] not in audit.LOG_FILE.read_text(encoding="utf-8")


# ---------- 4. Kundenname nur remote maskiert, lokal zurückübersetzt ----------
def test_customer_name_masked_in_remote_mode(remote_an, fake):
    fake.klassifikation = {**fake.klassifikation, "kategorie": "Backup/Daten", "prioritaet": "P2",
                           "aktion": {"name": "keine", "parameter": {}}}
    t = TICKETS["T07"]  # Bäckerei Ostermeier, Pfaffenhofen – Backup-Abfrage nennt den Kunden
    r = Agent(remote_llm("openrouter", fake)).process(t)
    assert r.route == "ki" and r.fehler == ""
    sent = json.dumps(fake.chat_bodies(), ensure_ascii=False)
    assert "Bäckerei Ostermeier" not in sent and "Pfaffenhofen" not in sent
    assert "Kunde: [KUNDE_1]" in sent
    assert any("Bäckerei Ostermeier" in i for i in r.systeminfo)  # lokal sieht der Techniker Klartext
    assert "(Bäckerei Ostermeier)" in r.antwort_entwurf  # Platzhalter lokal zurückübersetzt


def test_customer_name_stays_in_local_mode(fake):
    llm = OpenAICompatLLM(Profile(name="lokal", base_url=fake.url, model="fake-model", region="Test"))
    Agent(llm).process(TICKETS["T22"])
    sent = json.dumps(fake.chat_bodies(), ensure_ascii=False)
    assert "Kunde: Estrichbau Huber GmbH, Kösching" in sent and "[KUNDE_" not in sent


# ---------- 5. API-Key nie in Logs, Audit-Log oder Fehlermeldungen ----------
def test_api_key_never_in_logs_or_audit(remote_an, fake, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)  # auch Debug-Logs von openai/httpx prüfen
    llm = remote_llm("openrouter", fake)
    agent = Agent(llm)
    r1 = agent.process(TICKETS["T22"])
    fake.mode = "error_401"  # Server spiegelt den Key in der Fehlermeldung
    r2 = agent.process(TICKETS["T04"])
    assert r2.fehler
    monkeypatch.delenv("ALLOW_REMOTE")
    with pytest.raises(RemoteBlocked) as e:
        make_llm("openrouter")
    texte = [audit.LOG_FILE.read_text(encoding="utf-8"), caplog.text, repr(llm), str(e.value), r2.fehler,
             json.dumps([s.__dict__ for s in r1.steps + r2.steps], ensure_ascii=False, default=str)]
    for t in texte:
        assert FAKE_KEY not in t and FAKE_KEY[12:40] not in t
    # Der Key wurde aber wirklich benutzt – nur eben nirgends protokolliert
    assert any(r["headers"].get("authorization") == f"Bearer {FAKE_KEY}" for r in fake.requests)


# ---------- STACKIT-Profil gegen den Fake-Server ----------
def test_stackit_profile_against_fake_server(remote_an, fake):
    llm = remote_llm("stackit", fake)
    assert llm.available() == (True, "bereit")
    r = Agent(llm).process(TICKETS["T22"])
    assert r.route == "ki" and r.kategorie == "Sicherheit" and r.prioritaet == "P1"
    assert r.aktion.name == "geraet_isolieren" and r.aktion.status == "wartet_auf_freigabe"
    assert fake.remote_urls and all(
        u.startswith("https://api.openai-compat.model-serving.eu01.onstackit.cloud/v1/") for u in fake.remote_urls)
    body = fake.chat_bodies()[-1]
    assert body["model"] == "openai/gpt-oss-20b" and body["reasoning_effort"] == "low" and "provider" not in body
    e = [x for x in audit_eintraege() if x["ticket"] == "T22"]
    assert all(x["provider"] == "stackit" and x["remote"] is True and x["region"].startswith("STACKIT eu01") for x in e)
    assert [x["egress_check"] for x in e if x["schritt"] == "Egress-Prüfung"] == ["passed", "passed"]


def test_openrouter_sends_privacy_parameters(remote_an, fake):
    Agent(remote_llm("openrouter", fake)).process(TICKETS["T22"])
    for body in fake.chat_bodies():
        assert body["provider"] == {"data_collection": "deny", "zdr": True}
    assert all(u.startswith("https://openrouter.ai/api/v1/") for u in fake.remote_urls)
    # Audit-Log nennt, wer die Daten tatsächlich bekommen hat
    e = [x for x in audit_eintraege() if x["schritt"].startswith(("Klassifikation", "Antwortentwurf"))]
    assert len(e) == 2 and all(x["details"]["unteranbieter"] == "FakeAnbieter" for x in e)


# ---------- Audit-Kontext auch lokal ----------
def test_every_audit_entry_has_context():
    Agent(MockLLM()).process(TICKETS["T22"])
    for x in audit_eintraege():
        assert {"provider", "region", "remote", "egress_check"} <= set(x)
        assert x["provider"] == "mock" and x["remote"] is False and x["egress_check"] == "n/a"
