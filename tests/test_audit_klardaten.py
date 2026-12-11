"""M5: Das Audit-Log enthält keine Klardaten des Tickets – weder Kunde noch Absender, E-Mail oder maskierte Werte."""
import json

from agent import audit, config, pii, providers
from agent.llm import MockLLM, OpenAICompatLLM
from agent.pipeline import Agent
from fake_openai import FakeOpenAI

TICKETS = json.loads((config.DATA_DIR / "tickets.json").read_text(encoding="utf-8"))


def klarwerte(t: dict) -> set[str]:
    """Alles, was zu einer Person oder Firma gehört: Kunde (ganz und Firmenname), Absender, E-Mail, PII im Text."""
    m = pii.mask(f"{t['betreff']}\n{t['text']}", known_names=[t["absender"]["name"]])
    return {w for w in {t["kunde"], t["kunde"].split(",")[0], t["absender"]["name"], t["absender"]["email"],
                        *m.mapping.values()} if w}


def eintraege() -> list[dict]:
    return [json.loads(z) for z in audit.LOG_FILE.read_text(encoding="utf-8").splitlines()]


def pruefe_log():
    log = eintraege()
    funde = []
    for t in TICKETS:
        roh = "\n".join(json.dumps(e, ensure_ascii=False) for e in log if e["ticket"] == t["id"]).lower()
        funde += [(t["id"], w) for w in klarwerte(t) if w.lower() in roh]
    assert funde == []
    return log


def test_audit_without_plain_data_all_tickets_mock():
    a = Agent(MockLLM())
    for t in TICKETS:
        res = a.process(t)
        if res.aktion and res.aktion.status == "wartet_auf_freigabe":
            Agent.approve(res)
    log = pruefe_log()
    assert any(e["schritt"] == "Eingang" and "[KUNDE]" in e["details"]["text"] for e in log)


def test_audit_without_plain_data_remote(monkeypatch):
    monkeypatch.setenv("ALLOW_REMOTE", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-0123456789")
    with FakeOpenAI(models=("openai/gpt-oss-20b",)) as f:
        a = Agent(OpenAICompatLLM(providers.get("openrouter"), http_client=f.http_client()))
        for t in TICKETS:
            a.process(t)
    pruefe_log()


def test_write_scrubs_nested_case_insensitive_longest_first():
    e = audit.write("T", "x", "info",
                    {"text": "von Huber Bau GmbH, Passau und huber bau gmbh", "liste": [{"k": "ERIKA Muster"}],
                     "zahl": 3, "wort": "maximal"},
                    schwaerzen={"Huber Bau GmbH, Passau": "[KUNDE]", "Huber Bau GmbH": "[KUNDE]",
                                "Erika Muster": "[ABSENDER]", "Max": "[NAME_1]"})
    assert e["details"] == {"text": "von [KUNDE] und [KUNDE]", "liste": [{"k": "[ABSENDER]"}],
                            "zahl": 3, "wort": "maximal"}
