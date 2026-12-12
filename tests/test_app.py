"""M4: Oberfläche – Anbieter umschalten ohne Fehler (Remote über den Fake-Server, kein echtes Netz)."""
import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import agent.llm
import compare
from agent import audit, config, providers
from agent.llm import MockLLM, OpenAICompatLLM
from agent.providers import Profile
from fake_openai import FakeOpenAI
from test_compare import bericht

TICKET_LABEL = "Ticket aus dem Support-Postfach"  # wie in app.py

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def fake(monkeypatch):
    """Fake-Server für lokal UND remote; make_llm wird so umgebogen, dass nichts ins Netz geht."""
    with FakeOpenAI(models=("qwen2.5:3b", "openai/gpt-oss-20b")) as f:
        def fake_make_llm(provider=None, model=None):
            if provider == "mock":
                return MockLLM()
            if provider == "local":
                return OpenAICompatLLM(Profile(name="local", base_url=f.url, model=model or "qwen2.5:3b",
                                               region="Laptop"))
            return OpenAICompatLLM(providers.get(provider), http_client=f.http_client())

        monkeypatch.setattr(agent.llm, "make_llm", fake_make_llm)
        monkeypatch.setattr(config, "PROVIDER", "local")  # unabhängig von AGENT_PROVIDER der Shell
        st.cache_resource.clear()
        st.cache_data.clear()
        yield f


def app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def texte(elemente) -> str:
    return "\n".join(str(e.value) for e in elemente)


def knopf(at, label):
    return next(b for b in at.button if b.label == label)


def metrik(at, label):
    return next(m.value for m in at.metric if m.label == label)


def ticketwahl(at):
    return next(s for s in at.selectbox if s.label == TICKET_LABEL)


def test_switch_local_and_mock(fake):
    at = app()
    assert "Lokal – nichts verlässt den Rechner" in texte(at.sidebar.markdown)
    assert "Produktiv: STACKIT eu01 / SysTec-RZ – Zugang ausstehend" in texte(at.sidebar.markdown)
    at.sidebar.selectbox[0].select("mock").run()
    assert not at.exception and "MOCK-Modus" in texte(at.warning)
    at.sidebar.selectbox[0].select("local").run()
    assert not at.exception


def test_remote_without_allow_remote_shows_hint(fake):
    at = app()
    for _ in range(3):  # mehrere Reruns -> trotzdem nur ein Audit-Eintrag
        at.sidebar.selectbox[0].select("openrouter").run()
    assert not at.exception
    assert "ALLOW_REMOTE=1 streamlit run app.py" in texte(at.sidebar.error)
    assert knopf(at, "Ticket verarbeiten").disabled
    assert fake.remote_urls == [] and fake.chat_bodies() == []  # nichts an einen Remote-Host
    gesperrt = [json.loads(z) for z in audit.LOG_FILE.read_text(encoding="utf-8").splitlines()
                if '"Remote-Freigabe"' in z]
    assert len(gesperrt) == 1 and gesperrt[0]["provider"] == "openrouter"


def test_remote_demo_with_fake_server(fake, monkeypatch):
    monkeypatch.setenv("ALLOW_REMOTE", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-0123456789")
    at = app()
    at.sidebar.selectbox[0].select("openrouter").run()
    assert not at.exception
    assert "Demo: OpenRouter – nur synthetische, maskierte Daten" in texte(at.sidebar.markdown)
    assert "Demo-Modus OpenRouter" in texte(at.warning)
    assert not any("Eigenes Ticket" in o for o in ticketwahl(at).options)  # eigene Tickets nur lokal
    ticketwahl(at).select("T22").run()
    knopf(at, "Ticket verarbeiten").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert metrik(at, "Route") == "KI – Demo-API (OpenRouter)"
    assert metrik(at, "Tokens (ein / aus)") == "240 / 80"
    assert metrik(at, "Kosten") == "0.000025 USD"
    assert metrik(at, "Ticketdaten an externe Dienste") == "2"
    gesendet = next(e for e in at.expander if e.label.startswith("An den Anbieter gesendet"))
    assert "(2 Aufrufe)" in gesendet.label and "[KUNDE_1]" in texte(gesendet.code)
    assert "Estrichbau Huber" not in texte(gesendet.code)
    # zurück auf lokal: Zähler bleibt, das Remote-Ergebnis wird nicht als lokales angezeigt
    at.sidebar.selectbox[0].select("local").run()
    assert not at.exception
    assert metrik(at, "Ticketdaten an externe Dienste") == "2"
    assert not any(m.label == "Route" for m in at.metric)


def test_local_ticket_shows_tokens_time_cost(fake):
    at = app()
    assert any("Eigenes Ticket" in o for o in ticketwahl(at).options)
    ticketwahl(at).select("T22").run()
    knopf(at, "Ticket verarbeiten").click().run()
    assert not at.exception
    assert metrik(at, "Route") == "KI – lokales Modell"
    assert metrik(at, "Kosten") == "0 (keine API-Kosten)"
    assert metrik(at, "Ticketdaten an externe Dienste") == "0"
    assert not any(e.label.startswith("An den Anbieter gesendet") for e in at.expander)


def test_comparison_tab(fake, tmp_path, monkeypatch):
    for name, daten in {"testbericht_local_qwen2.5-3b.json": bericht("local", "qwen2.5:3b", False),
                        "testbericht_openrouter_x.json": bericht("openrouter", "openai/gpt-oss-20b", True)}.items():
        (tmp_path / name).write_text(json.dumps(daten), encoding="utf-8")
    compare.schreibe(*compare.lade(tmp_path), tmp_path)
    monkeypatch.setattr(config, "REPORT_DIR", tmp_path)
    at = app()
    assert compare.FUSSNOTE in texte(at.info)
    assert any(len(df.value) == 2 for df in at.dataframe)


def test_freigabe_karte(fake):
    """Schreibende Aktion: Karte mit Freigeben; erst der Klick führt sie aus."""
    at = app()
    at.sidebar.selectbox[0].select("mock").run()
    ticketwahl(at).select("T22").run()
    knopf(at, "Ticket verarbeiten").click().run()
    assert not at.exception
    assert "geraet_isolieren(HUB-NB03)" in texte(at.main.markdown)
    knopf(at, "Freigeben").click().run()
    assert not at.exception
    assert not any(b.label == "Freigeben" for b in at.button)
    assert "per EDR isoliert (simuliert)" in texte(at.main.markdown)


def test_eigenes_ticket_wird_als_text_angezeigt(fake):
    """Ticketinhalte landen in HTML-Bausteinen – sie müssen maskiert sein, sonst könnte ein Ticket die Seite verändern."""
    at = app()
    at.sidebar.selectbox[0].select("mock").run()
    ticketwahl(at).select("EIGEN").run()
    boese = '<img src=x onerror="alert(1)">'
    felder = {t.label: t for t in at.text_input}
    felder["Kunde"].input(f"Testfirma {boese} GmbH").run()
    felder = {t.label: t for t in at.text_input}
    felder["Betreff"].input("Drucker geht nicht").run()
    at.text_area[0].input("Der Drucker im Büro druckt nicht mehr. " + boese).run()
    knopf(at, "Ticket verarbeiten").click().run()
    assert not at.exception, [e.value for e in at.exception]
    html = texte(at.main.markdown)
    assert "Testfirma" in html and "&lt;img" in html
    assert "<img" not in html
