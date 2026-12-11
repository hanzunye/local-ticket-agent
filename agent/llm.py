"""Modell-Anbindung.

OpenAICompatLLM – ein Client für alle OpenAI-kompatiblen Endpunkte (Profil aus providers.toml).
                  Standard: Ollama lokal über http://127.0.0.1:11434/v1.
OllamaLLM       – alte native Ollama-Anbindung (/api/chat), bleibt zum Vergleich.
MockLLM         – Schlüsselwort-Attrappe, damit Tests und Oberfläche ohne Modell laufen.
                  Wird in der Oberfläche deutlich als MOCK markiert.

Alle Klassen merken sich jeden Prompt, damit Tests prüfen können,
dass keine Klardaten (E-Mail, Telefon, IBAN, Passwort …) beim Modell ankommen.
"""
from __future__ import annotations

import json
import os
import re
import time
from urllib.parse import urlparse

import requests

from . import audit, config, guard, providers
from .providers import Profile


class LLMError(RuntimeError):
    pass


class RemoteBlocked(LLMError):
    """Remote-Anbieter nicht freigegeben (ALLOW_REMOTE fehlt, Host nicht auf der Allowlist, kein HTTPS)."""


class EgressBlocked(LLMError):
    """Egress-Prüfung hat Klardaten im Prompt gefunden – nichts wurde gesendet."""

    def __init__(self, check: guard.EgressCheck) -> None:
        super().__init__(f"Egress-Prüfung: {check.grund} – Aufruf blockiert, nichts gesendet")
        self.check = check


def _strip_think(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    # Nicht geschlossener Denkblock (Antwort abgeschnitten): nichts davon ist eine Antwort
    return re.sub(r"<think>.*\Z", "", text, flags=re.S).strip()


def _parse_json(text: str) -> dict:
    text = _strip_think(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise LLMError(f"Keine JSON-Antwort: {text[:200]}")
        return json.loads(m.group(0))


class BaseLLM:
    backend = "base"
    region = "lokal"
    remote = False

    def __init__(self) -> None:
        self.calls = 0
        self.prompts: list[str] = []  # nur, was tatsächlich gesendet wurde
        self.total_ms = 0.0
        # Je Aufruf: ms, prompt_tokens, completion_tokens, reasoning_tokens, cost (falls vom Anbieter gemeldet)
        self.usage: list[dict] = []
        self.last_egress: guard.EgressCheck | None = None  # nur bei Remote-Aufrufen gesetzt

    @property
    def kontext(self) -> dict:
        """Für das Audit-Log: wohin gehen die Daten?"""
        return {"provider": self.backend, "region": self.region, "remote": self.remote}

    def abrechnung(self, usage: list[dict]) -> tuple[float | None, str, str]:
        """Kosten einer Reihe von Aufrufen: (Betrag, Währung, Quelle). Lokal fallen keine API-Kosten an."""
        return 0.0, "", "lokal – keine API-Kosten"

    def _record(self, *parts: str) -> None:
        self.calls += 1
        self.prompts.append("\n".join(parts))

    @property
    def label(self) -> str:
        return self.backend


class OllamaLLM(BaseLLM):
    backend = "ollama"
    region = "Laptop"

    def __init__(self, model: str = config.MODEL, url: str = config.OLLAMA_URL) -> None:
        super().__init__()
        host = urlparse(url).hostname
        if host not in config.ALLOWED_LLM_HOSTS:
            raise ValueError(f"Nur lokale Modell-Endpunkte erlaubt, nicht '{host}'")
        self.model, self.url = model, url.rstrip("/")

    @property
    def label(self) -> str:
        return f"{self.model} (lokal, Ollama)"

    def available(self) -> tuple[bool, str]:
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=2)
            names = [m.get("name", "") for m in r.json().get("models", [])]
            if not any(n == self.model or n.split(":")[0] == self.model.split(":")[0] for n in names):
                return False, f"Ollama läuft, aber Modell '{self.model}' fehlt: ollama pull {self.model}"
            return True, "bereit"
        except Exception as e:  # noqa: BLE001
            return False, f"Ollama nicht erreichbar ({e.__class__.__name__}). Starten mit: ollama serve"

    def _chat(self, system: str, user: str, as_json: bool) -> str:
        self._record(system, user)
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "options": {"temperature": 0, "num_ctx": 4096},
        }
        if as_json:
            body["format"] = "json"
        t0 = time.perf_counter()
        try:
            r = requests.post(f"{self.url}/api/chat", json=body, timeout=config.LLM_TIMEOUT_S)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMError(f"Ollama-Aufruf fehlgeschlagen: {e}") from e
        self.total_ms += (time.perf_counter() - t0) * 1000
        return r.json()["message"]["content"]

    # originals: nur für Remote-Anbieter relevant (Egress-Prüfung); lokal unbenutzt
    def chat_json(self, system: str, user: str, originals: list[str] | None = None) -> dict:
        return _parse_json(self._chat(system, user, as_json=True))

    def chat_text(self, system: str, user: str, originals: list[str] | None = None) -> str:
        return _strip_think(self._chat(system, user, as_json=False))


def _extra(obj, name: str):
    """Felder, die nicht im OpenAI-Schema stehen (z. B. reasoning_content), liegen in model_extra."""
    val = getattr(obj, name, None)
    if val is None:
        val = (getattr(obj, "model_extra", None) or {}).get(name)
    return val


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret and len(secret) > 6 else text


class OpenAICompatLLM(BaseLLM):
    """Ein Client für Ollama (/v1), OpenRouter, STACKIT … – nur base_url, model und Key wechseln.

    Lokale Profile: nur Endpunkte auf diesem Rechner.
    Remote-Profile: nur mit ALLOW_REMOTE=1, Host auf der Allowlist, HTTPS – geprüft beim Anlegen und
    vor jedem Aufruf. Vor jedem Versand läuft die Egress-Prüfung; ohne Originalwerte wird nicht gesendet.
    http_client: nur für Tests (Fake-Server statt echtem Netz).
    """

    backend = "openai_compat"

    def __init__(self, profile: Profile, model: str | None = None, http_client=None) -> None:
        super().__init__()
        self.profile = profile
        self.provider = profile.name
        self.region = profile.region
        self.remote = profile.remote
        if profile.remote:
            self._remote_freigabe()
        elif profile.host not in config.ALLOWED_LLM_HOSTS:
            raise ValueError(f"Profil '{profile.name}' ist als lokal markiert, zeigt aber auf "
                             f"'{profile.host}' – nur lokale Modell-Endpunkte erlaubt")
        import openai  # erst hier, damit Mock/Tests ohne das Paket laufen

        self._openai = openai
        self.model = model or profile.model
        self._key = profile.api_key()
        extra = {"http_client": http_client} if http_client is not None else {}
        self.client = openai.OpenAI(base_url=profile.base_url, api_key=self._key,
                                    timeout=config.LLM_TIMEOUT_S, max_retries=1, **extra)

    @property
    def kontext(self) -> dict:
        return {"provider": self.provider, "region": self.region, "remote": self.remote}

    def abrechnung(self, usage: list[dict]) -> tuple[float | None, str, str]:
        if not self.remote and self.profile.price_in is None:
            return 0.0, "", "lokal – keine API-Kosten"
        if not usage:
            return 0.0, self.profile.currency, "kein Modellaufruf"
        betraege = [u.get("cost") for u in usage]
        if all(b is not None for b in betraege):  # z. B. OpenRouter: tatsächlich abgerechneter Betrag
            return float(sum(betraege)), self.profile.currency, "vom Anbieter abgerechnet"
        listenpreis = self.profile.cost(sum(u["prompt_tokens"] for u in usage),
                                        sum(u["completion_tokens"] for u in usage))
        if listenpreis is not None:
            return listenpreis, self.profile.currency, "Listenpreis × Tokens"
        return None, self.profile.currency, "unbekannt"

    def _remote_freigabe(self) -> None:
        d = guard.check_remote(self.profile.host, urlparse(self.profile.base_url).scheme)
        if not d.erlaubt:
            audit.write("-", "Remote-Freigabe", "blockiert", {"grund": d.grund, "host": self.profile.host},
                        kontext={**self.kontext, "egress_check": "n/a"})
            raise RemoteBlocked(f"Remote-Anbieter '{self.provider}' blockiert: {d.grund}")

    def __repr__(self) -> str:  # nie den Client (mit Key) ausgeben
        return f"OpenAICompatLLM(provider={self.provider!r}, model={self.model!r})"

    @property
    def label(self) -> str:
        ort = "remote" if self.profile.remote else "lokal"
        return f"{self.model} ({ort} · {self.profile.region})"

    def available(self) -> tuple[bool, str]:
        try:
            ids = [m.id for m in self.client.models.list()]
        except self._openai.APIConnectionError as e:
            return False, f"Endpunkt nicht erreichbar ({e.__class__.__name__}). Lokal: ollama serve"
        except self._openai.APIError as e:
            return False, _redact(f"Endpunkt meldet Fehler: {e.__class__.__name__}", self._key)
        if self.model not in ids:
            hint = f": ollama pull {self.model}" if not self.profile.remote else ""
            return False, f"Modell '{self.model}' am Endpunkt nicht vorhanden{hint}"
        return True, "bereit"

    def _chat(self, system: str, user: str, as_json: bool, originals: list[str] | None) -> str:
        self.last_egress = None
        if self.remote:
            self._remote_freigabe()  # Freigabe gilt nur, solange ALLOW_REMOTE gesetzt ist
            self.last_egress = guard.check_egress([system, user], originals)
            if not self.last_egress.passed:
                raise EgressBlocked(self.last_egress)
        self._record(system, user)
        kwargs: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
        }
        if as_json:
            kwargs["response_format"] = {"type": "json_object"}
        if self.profile.reasoning_effort:
            kwargs["reasoning_effort"] = self.profile.reasoning_effort
        if self.profile.max_tokens:
            kwargs["max_tokens"] = self.profile.max_tokens
        if self.profile.extra_body:
            kwargs["extra_body"] = self.profile.extra_body
        t0 = time.perf_counter()
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except self._openai.APIError as e:
            raise LLMError(_redact(f"Modell-Aufruf fehlgeschlagen ({self.provider}): {e}", self._key)) from None
        ms = (time.perf_counter() - t0) * 1000
        self.total_ms += ms
        u = resp.usage
        details = getattr(u, "completion_tokens_details", None) if u else None
        self.usage.append({
            "ms": round(ms, 1),
            "prompt_tokens": getattr(u, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(u, "completion_tokens", 0) or 0,
            "reasoning_tokens": (getattr(details, "reasoning_tokens", 0) or 0) if details else 0,
            "cost": _extra(u, "cost") if u else None,
            "unteranbieter": _extra(resp, "provider"),  # OpenRouter: wer die Anfrage tatsächlich bearbeitet hat
        })
        if not resp.choices:
            raise LLMError(f"Leere Antwort von {self.provider}")
        msg = resp.choices[0].message
        # Denkschritte (reasoning_content / reasoning / <think>) werden verworfen – nur die finale Antwort zählt.
        content = _strip_think(msg.content or "")
        if not content:
            hat_denken = bool(_extra(msg, "reasoning_content") or _extra(msg, "reasoning"))
            grund = "nur Denkschritte, keine finale Antwort" if hat_denken else "leere Antwort"
            raise LLMError(f"{self.provider}: {grund} (finish_reason={resp.choices[0].finish_reason})")
        return content

    def chat_json(self, system: str, user: str, originals: list[str] | None = None) -> dict:
        return _parse_json(self._chat(system, user, as_json=True, originals=originals))

    def chat_text(self, system: str, user: str, originals: list[str] | None = None) -> str:
        return self._chat(system, user, as_json=False, originals=originals)


# ---------------------------------------------------------------------------
# Mock: nur für Tests ohne Modell. Keine "echte" KI – bewusst simpel.
# ---------------------------------------------------------------------------
_MOCK_KEYWORDS: list[tuple[str, dict[str, int]]] = [
    ("Sicherheit", {"phishing": 2, "geklickt": 2, "eset": 2, "bedrohung": 2, "virus": 2, "link": 1, "komisch": 1}),
    ("Backup/Daten", {"gelöscht": 2, "wiederherstellen": 2, "sicherung": 2, "backup": 2, "datei": 1}),
    ("Server/Dienste", {"server": 1, "laufwerk": 2, "srv-": 1, "portal": 2, "nicht privat": 2, "abrechnungsprogramm": 1}),
    ("Netzwerk/VPN/WLAN", {"vpn": 2, "wlan": 2, "router": 1, "verbindung": 1, "scanner": 1, "homeoffice": 1}),
    ("Drucker", {"drucker": 2, "druck": 1, "warteschlange": 2}),
    ("Konto/M365", {"teams": 2, "lizenz": 2, "authenticator": 2, "microsoft-konto": 2, "anmelden": 1}),
    ("E-Mail/Outlook", {"outlook": 2, "postfach": 2, "kalender": 2, "mail": 1}),
    ("Arbeitsplatz/Hardware", {"langsam": 2, "bildschirm": 2, "rechner": 1, "pc": 1, "laptop": 1, "hochfahren": 1}),
    ("Beratung/Sonstiges", {"empfehl": 2, "tisax": 2, "ist es okay": 2, "maßnahmen": 1, "termin": 1}),
]
_P1 = ["niemand", "alle ", "sofort", "steht", "geklickt", "bedrohung", "kunden warten", "mandanten rufen", "nicht privat"]
_P3 = ["keine eile", "wenn zeit", "diese woche", "wie kann ich", "empfehl", "termin", "fängt am montag"]


class MockLLM(BaseLLM):
    backend = "mock"
    region = "Mock (lokal, keine KI)"

    @property
    def label(self) -> str:
        return "MOCK – Schlüsselwort-Attrappe, keine echte KI"

    def available(self) -> tuple[bool, str]:
        return True, "Mock aktiv (nur für Tests)"

    def chat_json(self, system: str, user: str, originals: list[str] | None = None) -> dict:
        self._record(system, user)
        low = user.lower()
        scores = [(k, sum(w for kw, w in kws.items() if kw in low)) for k, kws in _MOCK_KEYWORDS]
        best = max(scores, key=lambda x: x[1])
        kat = best[0] if best[1] > 0 else "Beratung/Sonstiges"
        if "nicht geklickt" in low:
            prio = "P3"
        elif any(p in low for p in _P1):
            prio = "P1"
        elif any(p in low for p in _P3):
            prio = "P3"
        else:
            prio = "P2"
        geraet = re.search(r"\b[A-Z]{2,}-[A-Z0-9]{2,}\b", user)
        geraet = geraet.group(0) if geraet else ""
        msg = user.split("Nachricht:", 1)[-1].strip()
        summary = re.split(r"(?<=[.!?])\s", msg, maxsplit=1)[0][:140]
        aktion, param = "keine", {}
        if kat == "Drucker":
            aktion, param = "druckerwarteschlange_leeren", {"drucker": geraet or "Bürodrucker"}
        elif kat == "Backup/Daten" and ("gelöscht" in low or "wiederherstellen" in low):
            aktion, param = "sysbackup_wiederherstellen", {"pfad": "laut Ticket", "zeitpunkt": "laut Ticket"}
        elif kat == "Sicherheit" and "bedrohung" in low:
            aktion, param = "geraet_isolieren", {"geraet": geraet or "betroffenes Gerät"}
        elif kat == "Sicherheit" and prio == "P1":
            aktion, param = "ticket_eskalieren", {"an": "MDR-Team", "grund": summary}
        elif prio == "P1":
            aktion, param = "ticket_eskalieren", {"an": "2nd-Level/Bereitschaft", "grund": summary}
        return {"kategorie": kat, "prioritaet": prio, "zusammenfassung": summary, "geraet": geraet,
                "aktion": {"name": aktion, "parameter": param}, "begruendung": "Mock: Schlüsselwörter"}

    def chat_text(self, system: str, user: str, originals: list[str] | None = None) -> str:
        self._record(system, user)
        anrede = re.search(r"Absender:\s*(\[NAME_\d+\])", user)
        anrede = anrede.group(1) if anrede else ""
        steps = re.findall(r"^\d+\.\s+(.+)$", user.split("WISSEN:", 1)[-1], flags=re.M)[:3]
        lines = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)) or "Wir prüfen das und melden uns."
        return (f"Guten Tag {anrede},\n\nvielen Dank für Ihre Nachricht. Bitte probieren Sie zunächst:\n{lines}\n\n"
                "Falls das nicht hilft, melden Sie sich gern – wir schalten uns dann per Fernwartung auf.\n\n"
                "Viele Grüße\nIhr SysTec-Support-Team")


def make_llm(provider: str | None = None, model: str | None = None) -> BaseLLM:
    """provider: Profilname aus providers.toml, "mock" oder "ollama" (alte native Anbindung).
    model: überschreibt das Modell des Profils (sonst AGENT_MODEL, sonst Profil)."""
    name = provider or config.PROVIDER
    if name == "mock":
        return MockLLM()
    if name == "ollama":
        return OllamaLLM(model=model or config.MODEL)
    return OpenAICompatLLM(providers.get(name), model=model or os.environ.get("AGENT_MODEL") or None)
