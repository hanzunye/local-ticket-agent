"""M1: Provider-Profile und der OpenAI-kompatible Client – gegen einen lokalen Fake-Server."""
import json

import pytest

from agent import pii, providers
from agent.config import DATA_DIR
from agent.llm import LLMError, OpenAICompatLLM
from agent.pipeline import Agent
from agent.providers import Profile
from fake_openai import DENKEN, ENTWURF, KLASSIFIKATION, FakeOpenAI

TICKETS = {t["id"]: t for t in json.loads((DATA_DIR / "tickets.json").read_text(encoding="utf-8"))}


@pytest.fixture
def fake():
    with FakeOpenAI() as f:
        yield f


def local_profile(url: str, **kw) -> Profile:
    return Profile(name="fake", base_url=url, model="fake-model", region="Test", **kw)


# ---------- providers.toml ----------
def test_profiles_from_toml():
    p = providers.load()
    assert {"local", "openrouter", "stackit"} <= set(p)
    assert not p["local"].remote and p["local"].host == "127.0.0.1"
    assert p["openrouter"].remote and p["stackit"].remote
    # gleiches Modell bei Demo und Produktivziel
    assert p["openrouter"].model == p["stackit"].model == "openai/gpt-oss-20b"
    # Datenschutz-Parameter für OpenRouter
    assert p["openrouter"].extra_body["provider"] == {"data_collection": "deny", "zdr": True}
    # nur Namen von Umgebungsvariablen, keine Keys
    assert p["openrouter"].api_key_env == "OPENROUTER_API_KEY" and p["stackit"].api_key_env == "STACKIT_API_KEY"


def test_toml_rejects_unknown_fields(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text('[x]\nbase_url = "http://127.0.0.1:1/v1"\nmodel = "m"\napi_key = "sk-geheim"\n')
    with pytest.raises(ValueError, match="unbekannte Felder"):
        providers.load(f)


def test_cost_from_list_price():
    p = Profile(name="x", base_url="http://127.0.0.1/v1", model="m", price_in=0.15, price_out=0.25)
    assert p.cost(1_000_000, 1_000_000) == pytest.approx(0.40)
    assert Profile(name="y", base_url="http://127.0.0.1/v1", model="m").cost(10, 10) is None


# ---------- Lokale Profile: nur localhost (Remote-Regeln: test_remote.py) ----------
def test_local_profile_must_point_to_localhost():
    with pytest.raises(ValueError, match="nur lokale"):
        OpenAICompatLLM(Profile(name="falsch", base_url="https://api.example.com/v1", model="m", remote=False))


# ---------- Client gegen Fake-Server ----------
def test_json_mode_and_usage(fake):
    llm = OpenAICompatLLM(local_profile(fake.url))
    assert llm.available() == (True, "bereit")
    out = llm.chat_json("system", "user")
    assert out == KLASSIFIKATION
    body = fake.chat_bodies()[-1]
    assert body["response_format"] == {"type": "json_object"} and body["temperature"] == 0
    assert llm.calls == 1 and llm.usage[0]["prompt_tokens"] == 120 and llm.usage[0]["completion_tokens"] == 40
    assert llm.usage[0]["reasoning_tokens"] == 12 and llm.usage[0]["cost"] == pytest.approx(0.0000123)


@pytest.mark.parametrize("mode", ["reasoning_content", "reasoning", "think"])
def test_reasoning_is_dropped(fake, mode):
    fake.mode = mode
    llm = OpenAICompatLLM(local_profile(fake.url))
    assert llm.chat_json("s", "u") == KLASSIFIKATION
    text = llm.chat_text("s", "u")
    assert text == ENTWURF and DENKEN not in text


def test_only_reasoning_without_answer_is_an_error(fake):
    fake.mode = "only_reasoning"
    with pytest.raises(LLMError, match="keine finale Antwort"):
        OpenAICompatLLM(local_profile(fake.url)).chat_text("s", "u")


def test_reasoning_effort_and_extra_body_are_sent(fake):
    llm = OpenAICompatLLM(local_profile(fake.url, reasoning_effort="low", max_tokens=256,
                                        extra_body={"provider": {"zdr": True}}))
    llm.chat_text("s", "u")
    body = fake.chat_bodies()[-1]
    assert body["reasoning_effort"] == "low" and body["max_tokens"] == 256 and body["provider"] == {"zdr": True}


def test_missing_model_is_reported(fake):
    ok, msg = OpenAICompatLLM(local_profile(fake.url), model="gibt-es-nicht").available()
    assert not ok and "gibt-es-nicht" in msg


def test_api_key_not_in_error_message(fake, monkeypatch):
    monkeypatch.setenv("FAKE_KEY_ENV", "sk-test-0123456789abcdef")
    fake.mode = "error_401"
    llm = OpenAICompatLLM(local_profile(fake.url, api_key_env="FAKE_KEY_ENV"))
    assert "sk-test" not in repr(llm)
    with pytest.raises(LLMError) as e:
        llm.chat_text("s", "u")
    assert "sk-test-0123456789abcdef" not in str(e.value)
    assert fake.requests[-1]["headers"]["authorization"] == "Bearer sk-test-0123456789abcdef"


# ---------- Pipeline über den Fake-Server ----------
def test_pipeline_via_openai_compat(fake):
    fake.mode = "reasoning_content"
    llm = OpenAICompatLLM(local_profile(fake.url))
    r = Agent(llm).process(TICKETS["T22"])
    assert r.route == "ki" and r.kategorie == "Sicherheit" and r.prioritaet == "P1"
    assert r.aktion.name == "geraet_isolieren" and r.aktion.status == "wartet_auf_freigabe"
    assert "Max" in r.antwort_entwurf and DENKEN not in r.antwort_entwurf  # Platzhalter lokal zurückübersetzt
    # Was tatsächlich über HTTP ging, enthält keine Klardaten
    originals = r.mask.originals() + [TICKETS["T22"]["absender"]["email"]]
    sent = json.dumps(fake.chat_bodies(), ensure_ascii=False)
    assert len(fake.chat_bodies()) == 2 and pii.contains_pii(sent, originals) == []
