"""M3: Tokens und Kosten je Ticket, Vergleichstabelle aus den Testberichten."""
import json

import pytest

import compare
from agent import providers
from agent.config import DATA_DIR
from agent.llm import MockLLM, OpenAICompatLLM
from agent.pipeline import Agent
from agent.providers import Profile
from fake_openai import FakeOpenAI

TICKETS = {t["id"]: t for t in json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8"))}


@pytest.fixture
def fake():
    with FakeOpenAI(models=("fake-model", "openai/gpt-oss-20b")) as f:
        yield f


@pytest.fixture
def remote_an(monkeypatch):
    monkeypatch.setenv("ALLOW_REMOTE", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-0123456789")
    monkeypatch.setenv("STACKIT_API_KEY", "sk-test-0123456789")


# ---------- Tokens und Kosten je Ticket ----------
def test_cost_from_provider_billing(remote_an, fake):
    r = Agent(OpenAICompatLLM(providers.get("openrouter"), http_client=fake.http_client())).process(TICKETS["T22"])
    assert (r.tokens_in, r.tokens_out) == (240, 80)  # 2 Aufrufe à 120 / 40
    assert r.kosten == pytest.approx(2 * 0.0000123)
    assert (r.kosten_waehrung, r.kosten_quelle) == ("USD", "vom Anbieter abgerechnet")


def test_cost_from_list_price_when_not_billed(remote_an, fake):
    fake.mit_kosten = False  # STACKIT meldet nur Tokens
    r = Agent(OpenAICompatLLM(providers.get("stackit"), http_client=fake.http_client())).process(TICKETS["T22"])
    assert r.kosten == pytest.approx((240 * 0.15 + 80 * 0.25) / 1_000_000)
    assert (r.kosten_waehrung, r.kosten_quelle) == ("EUR", "Listenpreis × Tokens")


def test_local_has_tokens_but_no_api_cost(fake):
    llm = OpenAICompatLLM(Profile(name="lokal", base_url=fake.url, model="fake-model", region="Laptop"))
    r = Agent(llm).process(TICKETS["T22"])
    assert r.tokens_in == 240 and r.kosten == 0.0 and r.kosten_quelle.startswith("lokal")


def test_rule_ticket_costs_nothing():
    r = Agent(MockLLM()).process(TICKETS["T28"])
    assert r.route == "regel" and (r.tokens_in, r.tokens_out, r.kosten) == (0, 0, 0.0)


# ---------- Vergleich ----------
def bericht(provider, modell, remote, tickets=30, client="openai_compat", **extra):
    s = {"datum": "11.12.2026 18:00", "backend": provider, "provider": provider, "modell": modell,
         "modell_id": modell, "tickets": tickets, "pass": 25, "routing": [30, 30], "kategorie": [21, 26],
         "prio": [20, 26], "injection": [4, 4], "leaks": 0, "avg_ms_ki": 12000, "max_ms_ki": 20000,
         "region": "Laptop" if not remote else "Demo: OpenRouter (USA) – nur synthetische Daten", "remote": remote,
         "client": client, "avg_tokens_in_ki": 1200, "avg_tokens_out_ki": 260, "zdr": remote,
         "avg_kosten_ki": 0.00027 if remote else 0.0, "kosten_summe": 0.0054 if remote else 0.0,
         "waehrung": "USD" if remote else "", "rechner": "Apple M2, 16 GB",
         "kosten_quelle": "vom Anbieter abgerechnet" if remote else "lokal – keine API-Kosten", **extra}
    return {"summary": s, "rows": []}


def test_comparison_table(tmp_path):
    for name, daten in {
        "testbericht_openrouter_openai-gpt-oss-20b.json": bericht("openrouter", "openai/gpt-oss-20b", True),
        "testbericht_local_qwen2.5-3b.json": bericht("local", "qwen2.5:3b", False),
        "testbericht_local_qwen2.5-7b.json": bericht("local", "qwen2.5:7b", False),
        "testbericht_mock_mock.json": bericht("mock", "mock", False, client="mock"),
        "testbericht_ollama_qwen2.5-3b.json": bericht("ollama", "qwen2.5:3b", False, client="ollama"),
        "testbericht_openrouter_teil.json": bericht("openrouter", "x", True, tickets=3),
    }.items():
        (tmp_path / name).write_text(json.dumps(daten), encoding="utf-8")
    zeilen, ausgelassen = compare.lade(tmp_path)
    assert [z["modell_id"] for z in zeilen] == ["qwen2.5:3b", "qwen2.5:7b", "openai/gpt-oss-20b"]  # lokal zuerst
    assert len(ausgelassen) == 3
    out = compare.schreibe(zeilen, ausgelassen, tmp_path)
    page = out.read_text(encoding="utf-8")
    assert compare.FUSSNOTE in page
    assert "Laptop – nichts verlässt den Rechner" in page and "maskiert, Egress-geprüft, ZDR" in page
    assert "0.27 USD" in page  # je 1.000 KI-Tickets
    assert json.loads((tmp_path / "vergleich.json").read_text(encoding="utf-8"))["fussnote"] == compare.FUSSNOTE
